#!/usr/bin/env python3
"""Create purchase invoice CLI skill.

Creates purchase invoice records in NexERP database with header, line items,
and stock movement audit trail.
"""

import sys
import json
import argparse
from pathlib import Path
from typing import Dict, Any, List
from decimal import Decimal
from datetime import datetime

# Add lib to path
lib_path = Path(__file__).parent.parent / "lib"
sys.path.insert(0, str(lib_path))

try:
    from lib.db_connection import get_db_connection
    from lib.fuzzy_match import find_supplier, find_product, find_product_with_similarity
    from lib.calculators import calculate_invoice_totals
    from lib.validators import validate_date, validate_amount, validate_quantity
except ImportError:
    # Fallback for direct imports
    sys.path.insert(0, str(Path(__file__).parent.parent / "lib"))
    from db_connection import get_db_connection
    from fuzzy_match import find_supplier, find_product, find_product_with_similarity
    from calculators import calculate_invoice_totals
    from validators import validate_date, validate_amount, validate_quantity


def generate_invoice_number(conn, invoice_date: str) -> str:
    """Generate next invoice number in format PI{YY}{MM}{NNNN}.

    Args:
        conn: Database connection
        invoice_date: Invoice date string (YYYY-MM-DD)

    Returns:
        Invoice number like "PI25100047"
    """
    cursor = conn.cursor()

    # Parse date to get year/month
    date_obj = datetime.strptime(invoice_date, "%Y-%m-%d")
    year_suffix = date_obj.strftime("%y")  # 25
    month_suffix = date_obj.strftime("%m")  # 10

    prefix = f"PI{year_suffix}{month_suffix}"

    # Get highest invoice number for this month
    query = """
        SELECT DocRef_v
        FROM tbl_pinvoice_txn
        WHERE DocRef_v LIKE %s
        ORDER BY DocRef_v DESC
        LIMIT 1
    """

    cursor.execute(query, (f"{prefix}%",))
    result = cursor.fetchone()

    if result and result['DocRef_v']:
        # Extract sequence number and increment
        last_number = result['DocRef_v']
        sequence = int(last_number[-4:]) + 1
    else:
        # First invoice of the month
        sequence = 1

    return f"{prefix}{sequence:04d}"


def create_vendor_invoice(
    supplier_name: str,
    invoice_date: str,
    items: List[Dict[str, Any]],
    supplier_ref: str = None,
    tax_rate: float = 0.08,
    remark: str = None,
    verbose: bool = False
) -> Dict[str, Any]:
    """Create vendor invoice in database.

    Args:
        supplier_name: Supplier name (fuzzy match)
        invoice_date: Invoice date (YYYY-MM-DD)
        items: List of line items with product_name, quantity, unit_price
        supplier_ref: Supplier's invoice reference (optional)
        tax_rate: Tax rate as decimal (default 0.08 for 8%)
        remark: Invoice remark (optional)
        verbose: Print detailed progress

    Returns:
        Success dict with invoice details or error dict
    """
    conn = None

    try:
        # Step 1: Find supplier
        if verbose:
            print(f"[1/6] Looking up supplier: {supplier_name}")

        supplier = find_supplier(supplier_name)
        if not supplier:
            return {
                'success': False,
                'error': f'Supplier "{supplier_name}" not found',
                'suggestion': 'Try searching with partial name or abbreviation'
            }

        supplier_id = supplier['supplier_id']
        if verbose:
            print(f"      Found: {supplier['name']} (ID: {supplier_id})")

        # Step 2: Validate date
        if verbose:
            print(f"[2/6] Validating invoice date: {invoice_date}")

        date_validation = validate_date(invoice_date)
        if not date_validation['valid']:
            return {
                'success': False,
                'error': date_validation['error']
            }

        # Step 3: Resolve and validate all products
        if verbose:
            print(f"[3/6] Resolving {len(items)} products...")

        resolved_items = []
        fuzzy_matches = []  # Track fuzzy matched products

        for idx, item in enumerate(items, 1):
            product_name = item.get('product_name')
            quantity = item.get('quantity')
            unit_price = item.get('unit_price')
            discount = item.get('discount', 0)
            item_remark = item.get('remark')

            # Try fuzzy matching with similarity scoring (filter by supplier)
            product = find_product_with_similarity(product_name, threshold=0.75, supplier_id=supplier_id)

            if not product:
                # Skip this item instead of failing entire invoice
                if verbose:
                    print(f"      Item {idx}: SKIPPED - No match found for '{product_name}'")

                fuzzy_matches.append({
                    'item_number': idx,
                    'extracted_name': product_name,
                    'matched_product': None,
                    'similarity': 0.0,
                    'skipped': True,
                    'reason': 'No product match found (similarity < 75%)'
                })
                continue

            # Track if this was a fuzzy match
            if product.get('fuzzy_matched'):
                fuzzy_matches.append({
                    'item_number': idx,
                    'extracted_name': product_name,
                    'matched_product': product['name'],
                    'similarity': product['similarity'],
                    'skipped': False,
                    'needs_review': True
                })
                if verbose:
                    print(f"      Item {idx}: FUZZY MATCH - '{product_name}' → '{product['name']}' (similarity: {product['similarity']})")
            else:
                if verbose:
                    print(f"      Item {idx}: {product['name']} (ID: {product['item_id']})")

            # Validate quantity
            qty_valid = validate_quantity(quantity)
            if not qty_valid['valid']:
                return {
                    'success': False,
                    'error': f'Invalid quantity for item #{idx}: {qty_valid["error"]}'
                }

            # Validate price
            price_valid = validate_amount(unit_price)
            if not price_valid['valid']:
                return {
                    'success': False,
                    'error': f'Invalid price for item #{idx}: {price_valid["error"]}'
                }

            resolved_items.append({
                'item_id': product['item_id'],
                'product_name': product['name'],
                'extracted_description': product_name,  # Store original extracted text
                'sku': product['sku'],
                'quantity': quantity,
                'unit_price': unit_price,
                'discount': discount,
                'remark': item_remark
            })

        # If no items were resolved, fail
        if not resolved_items:
            return {
                'success': False,
                'error': 'No valid products found in invoice',
                'fuzzy_matches': fuzzy_matches
            }

        # Step 4: Calculate totals
        if verbose:
            print(f"[4/6] Calculating totals...")

        totals = calculate_invoice_totals(resolved_items, tax_rate)
        subtotal = totals['subtotal']
        tax = totals['tax']
        grand_total = totals['grand_total']

        if verbose:
            print(f"      Subtotal: RM {subtotal}")
            print(f"      Tax ({tax_rate*100}%): RM {tax}")
            print(f"      Grand Total: RM {grand_total}")

        # Step 5: Insert into database
        conn = get_db_connection()
        cursor = conn.cursor()

        if verbose:
            print(f"[5/6] Generating invoice number...")

        doc_ref = generate_invoice_number(conn, invoice_date)

        if verbose:
            print(f"      Invoice #: {doc_ref}")
            print(f"[6/6] Writing to database...")

        # Insert header (tbl_pinvoice_txn)
        header_query = """
            INSERT INTO tbl_pinvoice_txn (
                SiteId_i, LocId_i, SbaId_i, DocOba_i, DocSba_i, DocPrt_i,
                SuppId_i, DocRef_v, SuppRef_v, TxnDate_dd,
                SubTotal_d, TaxTotal_d, GrandTotal_d, Outstanding_d,
                CustomsForm_v, DocRemark_v, OwnerId_i, CreateId_i, UpdateId_i
            ) VALUES (
                1, 0, 1, 1, 1, 1,
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                '', %s, 1, 1, 1
            )
        """

        cursor.execute(header_query, (
            supplier_id,
            doc_ref,
            supplier_ref or '',
            invoice_date,
            float(subtotal),
            float(tax),
            float(grand_total),
            float(grand_total),  # Outstanding = GrandTotal initially
            remark or ''
        ))

        txn_id = cursor.lastrowid

        # Insert line items (tbl_pinvoice_item)
        item_query = """
            INSERT INTO tbl_pinvoice_item (
                TxnId_i, RowId_i, ItemId_i, StkId_i, Remark_v, ProdDescr_v,
                DocItm_i, Qty_d, TxnQty_d, Price_d, Discount_d,
                ActualPrice_d, TaxRate_d, TaxAmount_d, LineTotal_d
            ) VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )
        """

        for idx, item in enumerate(resolved_items, 1):
            qty = Decimal(str(item['quantity']))
            price = Decimal(str(item['unit_price']))
            disc_pct = Decimal(str(item['discount']))

            # Calculate line values
            line_total = qty * price
            disc_amount = line_total * (disc_pct / Decimal('100'))
            actual_price = price * (Decimal('1') - disc_pct / Decimal('100'))
            net_total = line_total - disc_amount
            tax_amount = net_total * Decimal(str(tax_rate))

            cursor.execute(item_query, (
                txn_id,
                idx,  # RowId_i
                item['item_id'],
                item['item_id'],  # StkId_i = ItemId_i
                item['remark'] or '',
                item['extracted_description'] or '',  # ProdDescr_v - original extracted text
                item['item_id'],  # DocItm_i
                float(qty),
                float(qty),  # TxnQty_d = Qty_d
                float(price),
                float(disc_pct),
                float(actual_price),
                float(tax_rate * 100),  # Store as percentage
                float(tax_amount),
                float(net_total)
            ))

        # Commit transaction
        conn.commit()

        if verbose:
            print(f"      SUCCESS: Invoice {doc_ref} created (TxnId: {txn_id})")

        # Determine status based on fuzzy matches
        has_fuzzy = any(m.get('needs_review') for m in fuzzy_matches)
        has_skipped = any(m.get('skipped') for m in fuzzy_matches)
        status = 'warning' if (has_fuzzy or has_skipped) else 'success'

        result = {
            'success': True,
            'invoice_number': doc_ref,
            'txn_id': txn_id,
            'supplier': supplier['name'],
            'invoice_date': invoice_date,
            'items_count': len(resolved_items),
            'subtotal': float(subtotal),
            'tax': float(tax),
            'grand_total': float(grand_total),
            'status': status
        }

        # Add fuzzy match info if applicable
        if fuzzy_matches:
            result['fuzzy_matches'] = fuzzy_matches
            skipped_count = sum(1 for m in fuzzy_matches if m.get('skipped'))
            fuzzy_count = sum(1 for m in fuzzy_matches if m.get('needs_review'))

            messages = []
            if fuzzy_count > 0:
                messages.append(f"{fuzzy_count} product(s) matched with fuzzy logic")
            if skipped_count > 0:
                messages.append(f"{skipped_count} product(s) skipped (no match found)")
            result['message'] = 'Invoice created - ' + ', '.join(messages) + ' - requires user review'

        return result

    except Exception as e:
        if conn:
            conn.rollback()
        return {
            'success': False,
            'error': f'Database error: {str(e)}'
        }
    finally:
        if conn:
            conn.close()


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Create vendor invoice (purchase invoice) in NexERP database'
    )

    parser.add_argument(
        '--supplier-name',
        required=True,
        help='Supplier name (fuzzy match supported)'
    )

    parser.add_argument(
        '--invoice-date',
        required=True,
        help='Invoice date (YYYY-MM-DD format)'
    )

    parser.add_argument(
        '--items',
        required=True,
        help='JSON array of line items with product_name, quantity, unit_price'
    )

    parser.add_argument(
        '--supplier-ref',
        help='Supplier invoice reference number'
    )

    parser.add_argument(
        '--tax-rate',
        type=float,
        default=0.08,
        help='Tax rate as decimal (default: 0.08 for 8%% SST)'
    )

    parser.add_argument(
        '--remark',
        help='Invoice remark/notes'
    )

    parser.add_argument(
        '--json',
        action='store_true',
        help='Output as JSON'
    )

    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Print detailed progress'
    )

    args = parser.parse_args()

    # Parse items JSON
    try:
        items = json.loads(args.items)
        if not isinstance(items, list) or len(items) == 0:
            print(json.dumps({
                'success': False,
                'error': 'Items must be a non-empty JSON array'
            }))
            sys.exit(1)
    except json.JSONDecodeError as e:
        print(json.dumps({
            'success': False,
            'error': f'Invalid JSON for items: {str(e)}'
        }))
        sys.exit(1)

    # Create invoice
    result = create_vendor_invoice(
        supplier_name=args.supplier_name,
        invoice_date=args.invoice_date,
        items=items,
        supplier_ref=args.supplier_ref,
        tax_rate=args.tax_rate,
        remark=args.remark,
        verbose=args.verbose
    )

    # Output result
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result['success']:
            print(f"SUCCESS: Created invoice {result['invoice_number']}")
            print(f"  Supplier: {result['supplier']}")
            print(f"  Grand Total: RM {result['grand_total']:.2f}")
        else:
            print(f"ERROR: {result['error']}")

    # Exit code
    sys.exit(0 if result['success'] else 1)


if __name__ == "__main__":
    main()
