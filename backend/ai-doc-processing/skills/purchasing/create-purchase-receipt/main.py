#!/usr/bin/env python3
"""
Create Purchase Receipt (Goods Receipt) Skill

Creates GR record in NexERP when goods are physically received from supplier.
Triggered by supplier's Delivery Order.
"""

import sys
import os
import json
import argparse
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Any, Optional

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

try:
    from lib.db_connection import get_db_connection
    from lib.fuzzy_match import find_supplier, find_product
    from lib.validators import validate_date, validate_amount, validate_quantity
    from lib.calculators import calculate_line_total
except ImportError:
    # Fallback for direct execution
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
    from lib.db_connection import get_db_connection
    from lib.fuzzy_match import find_supplier, find_product
    from lib.validators import validate_date, validate_amount, validate_quantity
    from lib.calculators import calculate_line_total

import pymysql


def generate_gr_number(conn, receipt_date: str) -> str:
    """Generate next GR number for the given month."""
    cursor = conn.cursor()

    date_obj = datetime.strptime(receipt_date, "%Y-%m-%d")
    year_suffix = date_obj.strftime("%y")
    month_suffix = date_obj.strftime("%m")
    prefix = f"GR{year_suffix}{month_suffix}"

    query = """
        SELECT DocRef_v
        FROM tbl_preceipt_txn
        WHERE DocRef_v LIKE %s
        ORDER BY DocRef_v DESC
        LIMIT 1
    """

    cursor.execute(query, (f"{prefix}%",))
    result = cursor.fetchone()

    if result and result['DocRef_v']:
        last_number = result['DocRef_v']
        try:
            sequence = int(last_number[-4:]) + 1
        except (ValueError, IndexError):
            sequence = 1
    else:
        sequence = 1

    return f"{prefix}{sequence:04d}"


def create_purchase_receipt(
    supplier_name: str,
    receipt_date: str,
    items: List[Dict[str, Any]],
    delivery_order: Optional[str] = None,
    po_reference: Optional[str] = None,
    remark: Optional[str] = None,
    verbose: bool = False
) -> Dict[str, Any]:
    """Create goods receipt record in database."""

    try:
        # 1. Validate date
        date_validation = validate_date(receipt_date)
        if not date_validation['valid']:
            return {'success': False, 'error': date_validation['error']}

        # 2. Find supplier
        if verbose:
            print(f"Searching for supplier: {supplier_name}")

        supplier = find_supplier(supplier_name)
        if not supplier:
            return {
                'success': False,
                'error': f"Supplier '{supplier_name}' not found",
                'suggestion': "Try searching with partial name or check tbl_supplier"
            }

        supplier_id = supplier['supplier_id']
        if verbose:
            print(f"Found supplier: {supplier['name']} (ID: {supplier_id})")

        # 3. Validate and process items
        if not items or len(items) == 0:
            return {'success': False, 'error': 'Items array cannot be empty'}

        processed_items = []
        subtotal = Decimal('0.00')

        for idx, item in enumerate(items, 1):
            product_name = item.get('product_name', '')
            quantity = item.get('quantity', 0)
            unit_price = item.get('unit_price', 0)
            discount = item.get('discount', 0)
            item_remark = item.get('remark', '')

            # Find product
            product = find_product(product_name)
            if not product:
                return {
                    'success': False,
                    'error': f"Product '{product_name}' not found (item #{idx})"
                }

            # Validate quantity
            qty_validation = validate_quantity(quantity)
            if not qty_validation['valid']:
                return {
                    'success': False,
                    'error': f"Invalid quantity for item #{idx}: {qty_validation['error']}"
                }

            # Validate price
            price_validation = validate_amount(unit_price)
            if not price_validation['valid']:
                return {
                    'success': False,
                    'error': f"Invalid price for item #{idx}: {price_validation['error']}"
                }

            # Calculate line total
            line_total = calculate_line_total(quantity, unit_price)

            # Apply discount if any
            if discount > 0:
                if discount < 0 or discount > 100:
                    return {
                        'success': False,
                        'error': f"Invalid discount for item #{idx}: must be 0-100"
                    }
                discount_amount = line_total * (Decimal(str(discount)) / Decimal('100'))
                line_total = line_total - discount_amount
            else:
                discount_amount = Decimal('0.00')

            subtotal += line_total

            processed_items.append({
                'item_id': product['item_id'],
                'product_name': product['name'],
                'sku': product['sku'],
                'quantity': quantity,
                'unit_price': unit_price,
                'discount': discount,
                'discount_amount': discount_amount,
                'line_total': line_total,
                'remark': item_remark
            })

        # GR typically has no tax (tax is on invoice)
        grand_total = subtotal

        # 4. Create database records
        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            # Generate GR number
            gr_number = generate_gr_number(conn, receipt_date)

            if verbose:
                print(f"Creating GR: {gr_number}")
                print(f"  Subtotal: RM {subtotal}")
                print(f"  Grand Total: RM {grand_total}")

            # Insert header
            header_query = """
                INSERT INTO tbl_preceipt_txn (
                    SiteId_i, LocId_i, SbaId_i, DocOba_i, DocSba_i, DocPrt_i,
                    SuppId_i, DocRef_v, SuppRef_v, TxnDate_dd,
                    SubTotal_d, GrandTotal_d, Outstanding_d, Allocated_d,
                    DocRemark_v, OwnerId_i, _Status_c, DocStatus_c,
                    Locked_c, Void_c, TransId_i, UpdateKey_i, VoidId_i,
                    CreateId_i, UpdateId_i, CreateDate_dt, UpdateDate_dt
                ) VALUES (
                    1, 0, 1, 1, 1, 1,
                    %s, %s, %s, %s,
                    %s, %s, %s, 0.00,
                    %s, 1, 'A', 'P',
                    'N', 'N', 1, 1, 0,
                    1, 1, NOW(), NOW()
                )
            """

            header_values = (
                supplier_id,
                gr_number,
                delivery_order or '',
                receipt_date,
                float(subtotal),
                float(grand_total),
                float(grand_total),
                remark or ''
            )

            cursor.execute(header_query, header_values)
            txn_id = cursor.lastrowid

            if verbose:
                print(f"  Created header (TxnId: {txn_id})")

            # Insert items
            item_query = """
                INSERT INTO tbl_preceipt_item (
                    TxnId_i, RowId_i, ProwId_i, ParentId_i,
                    ItemId_i, StkId_i, Remark_v, ProdDescr_v, DocItm_i,
                    Batch_v, CurrId_i,
                    Qty_d, TxnQty_d, QtyDone_d, RtnQtydone_d,
                    TxnuomId_i, TxnqtyDecimal_i, ConvertQty_d, QtyDecimal_i,
                    Price_d, PriceDecimal_i, Discount_d, DiscountFlag_c, DiscountAmount_d,
                    ActualPrice_d, TaxRate_d, TaxAmount_d, LineTotal_d, HomeLinetotal_d, TotalTaxamount_d,
                    StkCtrl_c, UpdateKey_i, Void_c, QtyStatus_c,
                    TransId_i, UpdateId_i, UpdateDate_dt
                ) VALUES (
                    %s, %s, %s, 0,
                    %s, %s, %s, %s, %s,
                    '', 1,
                    %s, %s, 0.00, 0.00,
                    1, 2, 1.00, 2,
                    %s, 2, %s, 'P', %s,
                    %s, 0, 0.00, %s, %s, 0.00,
                    'Y', 1, 'N', 'P',
                    1, 1, NOW()
                )
            """

            for idx, item in enumerate(processed_items, 1):
                item_values = (
                    txn_id,
                    idx,
                    idx,
                    item['item_id'],
                    item['item_id'],
                    item['remark'],
                    item['product_name'],
                    item['item_id'],  # DocItm_i
                    float(item['quantity']),
                    float(item['quantity']),
                    float(item['unit_price']),
                    float(item['discount']),
                    float(item['discount_amount']),
                    float(item['unit_price']),
                    float(item['line_total']),
                    float(item['line_total'])
                )

                cursor.execute(item_query, item_values)

                if verbose:
                    print(f"  Added item {idx}: {item['product_name']} (Qty: {item['quantity']})")

            # Insert movement records (inventory update)
            movement_query = """
                INSERT INTO tbl_preceipt_movement (
                    SiteId_i, LocId_i, TxnId_i, RowId_i, ProwId_i,
                    ChildId_i, TxntypeId_i, TxnDate_dd, DocRef_v,
                    CurrId_i, ItemId_i, StkId_i, Qty_d, UomId_i,
                    TxnQty_d, TxnuomId_i, Discount_d,
                    Flag_c, MrpFlag_c, UpdateKey_i, Void_c,
                    TransId_i, CreateId_i, CreateDate_dt
                ) VALUES (
                    1, 0, %s, %s, %s,
                    0, 3, %s, %s,
                    1, %s, %s, %s, 1,
                    %s, 1, 0.00,
                    'I', 'N', 1, 'N',
                    1, 1, NOW()
                )
            """

            for idx, item in enumerate(processed_items, 1):
                movement_values = (
                    txn_id,
                    idx,
                    idx,
                    receipt_date,
                    gr_number,
                    item['item_id'],
                    item['item_id'],  # StkId_i
                    float(item['quantity']),
                    float(item['quantity'])
                )

                cursor.execute(movement_query, movement_values)

            # Commit transaction
            conn.commit()

            if verbose:
                print(f"✓ Successfully created GR: {gr_number}")

            return {
                'success': True,
                'gr_number': gr_number,
                'txn_id': txn_id,
                'supplier': supplier['name'],
                'receipt_date': receipt_date,
                'items_count': len(processed_items),
                'subtotal': float(subtotal),
                'grand_total': float(grand_total),
                'delivery_order': delivery_order,
                'po_reference': po_reference
            }

        except pymysql.Error as e:
            conn.rollback()
            return {
                'success': False,
                'error': f'Database error: {str(e)}'
            }
        finally:
            conn.close()

    except Exception as e:
        return {
            'success': False,
            'error': f'Unexpected error: {str(e)}'
        }


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Create Purchase Receipt (GR) in NexERP database'
    )

    parser.add_argument('--supplier-name', required=True, help='Supplier name')
    parser.add_argument('--receipt-date', required=True, help='Receipt date (YYYY-MM-DD)')
    parser.add_argument('--items', required=True, help='Items JSON array')
    parser.add_argument('--delivery-order', help='Delivery order number')
    parser.add_argument('--po-reference', help='Purchase order reference')
    parser.add_argument('--remark', help='Additional remarks')
    parser.add_argument('--json', action='store_true', help='Output as JSON')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')

    args = parser.parse_args()

    # Parse items JSON
    try:
        items = json.loads(args.items)
        if not isinstance(items, list):
            print(json.dumps({'success': False, 'error': 'Items must be a JSON array'}))
            sys.exit(1)
    except json.JSONDecodeError as e:
        print(json.dumps({'success': False, 'error': f'Invalid JSON: {str(e)}'}))
        sys.exit(1)

    # Create GR
    result = create_purchase_receipt(
        supplier_name=args.supplier_name,
        receipt_date=args.receipt_date,
        items=items,
        delivery_order=args.delivery_order,
        po_reference=args.po_reference,
        remark=args.remark,
        verbose=args.verbose
    )

    # Output
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result['success']:
            print(f"✓ Goods Receipt Created: {result['gr_number']}")
            print(f"  Supplier: {result['supplier']}")
            print(f"  Total: RM {result['grand_total']:.2f}")
        else:
            print(f"✗ Error: {result['error']}")
            sys.exit(1)


if __name__ == "__main__":
    main()
