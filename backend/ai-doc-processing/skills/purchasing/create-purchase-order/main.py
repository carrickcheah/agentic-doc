#!/usr/bin/env python3
"""Create purchase order (PO) CLI skill.

Creates purchase order records in NexERP database with header, line items,
and stock movement tracking.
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
    from lib.fuzzy_match import find_supplier, find_product
    from lib.calculators import calculate_invoice_totals
    from lib.validators import validate_date, validate_amount, validate_quantity
except ImportError:
    # Fallback for direct imports
    sys.path.insert(0, str(Path(__file__).parent.parent / "lib"))
    from db_connection import get_db_connection
    from fuzzy_match import find_supplier, find_product
    from calculators import calculate_invoice_totals
    from validators import validate_date, validate_amount, validate_quantity


def generate_po_number(conn, order_date: str) -> str:
    """Generate next PO number in format PO{YY}{MM}{NNNN}.

    Args:
        conn: Database connection
        order_date: Order date string (YYYY-MM-DD)

    Returns:
        PO number like "PO25100036"
    """
    cursor = conn.cursor()

    # Parse date to get year/month
    date_obj = datetime.strptime(order_date, "%Y-%m-%d")
    year_suffix = date_obj.strftime("%y")  # 25
    month_suffix = date_obj.strftime("%m")  # 10

    prefix = f"PO{year_suffix}{month_suffix}"

    # Get highest PO number for this month
    query = """
        SELECT DocRef_v
        FROM tbl_porder_txn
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
        # First PO of the month
        sequence = 1

    return f"{prefix}{sequence:04d}"


def create_purchase_order(
    supplier_name: str,
    order_date: str,
    items: List[Dict[str, Any]],
    supplier_ref: str = None,
    expiry_date: str = None,
    tax_rate: float = 0.06,
    remark: str = None,
    verbose: bool = False
) -> Dict[str, Any]:
    """Create purchase order in database.

    Args:
        supplier_name: Supplier name (fuzzy match)
        order_date: Order date (YYYY-MM-DD)
        items: List of line items with product_name, quantity, unit_price
        supplier_ref: Supplier's reference (optional)
        expiry_date: PO expiry date (YYYY-MM-DD, optional)
        tax_rate: Tax rate as decimal (default 0.06 for 6%)
        remark: PO remark (optional)
        verbose: Print detailed progress

    Returns:
        Success dict with PO details or error dict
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

        # Step 2: Validate dates
        if verbose:
            print(f"[2/6] Validating order date: {order_date}")

        date_validation = validate_date(order_date)
        if not date_validation['valid']:
            return {
                'success': False,
                'error': date_validation['error']
            }

        # Validate expiry date if provided
        if expiry_date:
            expiry_validation = validate_date(expiry_date)
            if not expiry_validation['valid']:
                return {
                    'success': False,
                    'error': f'Invalid expiry date: {expiry_validation["error"]}'
                }

        # Step 3: Resolve and validate all products
        if verbose:
            print(f"[3/6] Resolving {len(items)} products...")

        resolved_items = []
        for idx, item in enumerate(items, 1):
            product_name = item.get('product_name')
            quantity = item.get('quantity')
            unit_price = item.get('unit_price')
            discount = item.get('discount', 0)
            item_remark = item.get('remark')

            # Find product
            product = find_product(product_name)
            if not product:
                return {
                    'success': False,
                    'error': f'Product "{product_name}" not found (item #{idx})'
                }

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
                'sku': product['sku'],
                'quantity': quantity,
                'unit_price': unit_price,
                'discount': discount,
                'remark': item_remark
            })

            if verbose:
                print(f"      Item {idx}: {product['name']} (ID: {product['item_id']})")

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
            print(f"[5/6] Generating PO number...")

        po_number = generate_po_number(conn, order_date)

        if verbose:
            print(f"      PO #: {po_number}")
            print(f"[6/6] Writing to database...")

        # Insert header (tbl_porder_txn)
        header_query = """
            INSERT INTO tbl_porder_txn (
                SiteId_i, LocId_i, SbaId_i, DocOba_i, DocSba_i, DocPrt_i,
                SuppId_i, DocRef_v, SuppRef_v, TxnDate_dd, ExpiryDate_dd,
                SubTotal_d, GrandTotal_d, Outstanding_d,
                DocRemark_v, OwnerId_i, _Status_c,
                CreateId_i, UpdateId_i
            ) VALUES (
                1, 0, 1, 0, 0, 1,
                %s, %s, %s, %s, %s,
                %s, %s, %s,
                %s, 1, 'P',
                1, 1
            )
        """

        cursor.execute(header_query, (
            supplier_id,
            po_number,
            supplier_ref or '',
            order_date,
            expiry_date,
            float(subtotal),
            float(grand_total),
            float(grand_total),  # Outstanding = GrandTotal initially
            remark or ''
        ))

        txn_id = cursor.lastrowid

        # Insert line items (tbl_porder_item)
        item_query = """
            INSERT INTO tbl_porder_item (
                TxnId_i, RowId_i, ItemId_i, StkId_i, Remark_v,
                DocItm_i, Qty_d, TxnQty_d, Price_d, Discount_d,
                ActualPrice_d, LineTotal_d
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s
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

            cursor.execute(item_query, (
                txn_id,
                idx,  # RowId_i
                item['item_id'],
                item['item_id'],  # StkId_i = ItemId_i
                item['remark'] or '',
                item['item_id'],  # DocItm_i
                float(qty),
                float(qty),  # TxnQty_d = Qty_d
                float(price),
                float(disc_pct),
                float(actual_price),
                float(net_total)
            ))

        # Commit transaction
        conn.commit()

        if verbose:
            print(f"      SUCCESS: PO {po_number} created (TxnId: {txn_id})")

        return {
            'success': True,
            'po_number': po_number,
            'txn_id': txn_id,
            'supplier': supplier['name'],
            'order_date': order_date,
            'items_count': len(resolved_items),
            'subtotal': float(subtotal),
            'tax': float(tax),
            'grand_total': float(grand_total),
            'status': 'Pending'
        }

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
        description='Create purchase order (PO) in NexERP database'
    )

    parser.add_argument(
        '--supplier-name',
        required=True,
        help='Supplier name (fuzzy match supported)'
    )

    parser.add_argument(
        '--order-date',
        required=True,
        help='Order date (YYYY-MM-DD format)'
    )

    parser.add_argument(
        '--items',
        required=True,
        help='JSON array of line items with product_name, quantity, unit_price'
    )

    parser.add_argument(
        '--supplier-ref',
        help='Supplier reference number'
    )

    parser.add_argument(
        '--expiry-date',
        help='PO expiry date (YYYY-MM-DD format)'
    )

    parser.add_argument(
        '--tax-rate',
        type=float,
        default=0.06,
        help='Tax rate as decimal (default: 0.06 for 6%%)'
    )

    parser.add_argument(
        '--remark',
        help='PO remark/notes'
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

    # Create PO
    result = create_purchase_order(
        supplier_name=args.supplier_name,
        order_date=args.order_date,
        items=items,
        supplier_ref=args.supplier_ref,
        expiry_date=args.expiry_date,
        tax_rate=args.tax_rate,
        remark=args.remark,
        verbose=args.verbose
    )

    # Output result
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result['success']:
            print(f"SUCCESS: Created PO {result['po_number']}")
            print(f"  Supplier: {result['supplier']}")
            print(f"  Grand Total: RM {result['grand_total']:.2f}")
            print(f"  Status: {result['status']}")
        else:
            print(f"ERROR: {result['error']}")

    # Exit code
    sys.exit(0 if result['success'] else 1)


if __name__ == "__main__":
    main()
