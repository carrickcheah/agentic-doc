#!/usr/bin/env python3
"""
Create Purchase Return (PRT) Skill

Creates PRT record in NexERP when returning defective/wrong goods to supplier.
Triggered by Quality Inspection Report showing failed items.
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


def generate_prt_number(conn, return_date: str) -> str:
    """Generate next PRT number for the given month."""
    cursor = conn.cursor()

    date_obj = datetime.strptime(return_date, "%Y-%m-%d")
    year_suffix = date_obj.strftime("%y")
    month_suffix = date_obj.strftime("%m")
    prefix = f"PRT{year_suffix}{month_suffix}"

    query = """
        SELECT DocRef_v
        FROM tbl_preturn_txn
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


def create_purchase_return(
    supplier_name: str,
    return_date: str,
    items: List[Dict[str, Any]],
    gr_reference: Optional[str] = None,
    qir_reference: Optional[str] = None,
    remark: Optional[str] = None,
    verbose: bool = False
) -> Dict[str, Any]:
    """Create purchase return record in database."""

    try:
        # 1. Validate date
        date_validation = validate_date(return_date)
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
            reason = item.get('reason', 'Defective')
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
            subtotal += line_total

            processed_items.append({
                'item_id': product['item_id'],
                'product_name': product['name'],
                'sku': product['sku'],
                'quantity': quantity,
                'unit_price': unit_price,
                'line_total': line_total,
                'reason': reason,
                'remark': item_remark
            })

        # PRT has no tax
        grand_total = subtotal

        # 4. Create database records
        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            # Generate PRT number
            prt_number = generate_prt_number(conn, return_date)

            if verbose:
                print(f"Creating PRT: {prt_number}")
                print(f"  Subtotal: RM {subtotal}")
                print(f"  Grand Total: RM {grand_total}")

            # Insert header (PRT table doesn't have Outstanding_d/Allocated_d)
            header_query = """
                INSERT INTO tbl_preturn_txn (
                    SiteId_i, LocId_i, SbaId_i, DocOba_i, DocSba_i, DocPrt_i,
                    SuppId_i, DocRef_v, SuppRef_v, TxnDate_dd,
                    SubTotal_d, GrandTotal_d,
                    DocRemark_v, OwnerId_i, _Status_c, DocStatus_c,
                    Locked_c, Void_c, TransId_i, UpdateKey_i, VoidId_i,
                    CreateId_i, UpdateId_i, CreateDate_dt, UpdateDate_dt
                ) VALUES (
                    1, 0, 1, 1, 1, 1,
                    %s, %s, %s, %s,
                    %s, %s,
                    %s, 1, 'A', 'P',
                    'N', 'N', 1, 1, 0,
                    1, 1, NOW(), NOW()
                )
            """

            # Build remark with references
            full_remark = remark or ''
            if gr_reference:
                full_remark = f"GR: {gr_reference}. {full_remark}".strip()
            if qir_reference:
                full_remark = f"QIR: {qir_reference}. {full_remark}".strip()

            header_values = (
                supplier_id,
                prt_number,
                gr_reference or '',
                return_date,
                float(subtotal),
                float(grand_total),
                full_remark
            )

            cursor.execute(header_query, header_values)
            txn_id = cursor.lastrowid

            if verbose:
                print(f"  Created header (TxnId: {txn_id})")

            # Insert items (PRT items don't have price fields, just quantities)
            item_query = """
                INSERT INTO tbl_preturn_item (
                    TxnId_i, RowId_i, ProwId_i, ParentId_i,
                    ItemId_i, StkId_i, Note_v, ProdDescr_v, DocItm_i,
                    Batch_v, CurrId_i,
                    Qty_d, UomId_i, TxnQty_d, TxnuomId_i, TxnqtyDecimal_i,
                    ConvertQty_d, QtyDecimal_i, QtyDone_d, ClaimQtydone_d,
                    StkCtrl_c, UpdateKey_i, Void_c, QtyStatus_c,
                    TransId_i, UpdateId_i, UpdateDate_dt
                ) VALUES (
                    %s, %s, %s, 0,
                    %s, %s, %s, %s, %s,
                    '', 1,
                    %s, 1, %s, 1, 2,
                    1.00, 2, 0.00, 0.00,
                    'Y', 1, 'N', 'P',
                    1, 1, NOW()
                )
            """

            for idx, item in enumerate(processed_items, 1):
                # Combine reason and remark for Note field
                item_note = f"{item['reason']}. {item['remark']}".strip('. ')

                item_values = (
                    txn_id,
                    idx,
                    idx,
                    item['item_id'],
                    item['item_id'],
                    item_note,
                    item['product_name'],
                    item['item_id'],  # DocItm_i
                    float(item['quantity']),
                    float(item['quantity'])
                )

                cursor.execute(item_query, item_values)

                if verbose:
                    print(f"  Added item {idx}: {item['product_name']} (Qty: {item['quantity']}, Reason: {item['reason']})")

            # Insert movement records (inventory reduction - OUTGOING)
            movement_query = """
                INSERT INTO tbl_preturn_movement (
                    SiteId_i, LocId_i, TxnId_i, RowId_i, ProwId_i,
                    ChildId_i, TxntypeId_i, TxnDate_dd, DocRef_v,
                    CurrId_i, ItemId_i, StkId_i, Qty_d, UomId_i,
                    TxnQty_d, TxnuomId_i, Discount_d,
                    Flag_c, MrpFlag_c, UpdateKey_i, Void_c,
                    TransId_i, CreateId_i, CreateDate_dt
                ) VALUES (
                    1, 0, %s, %s, %s,
                    0, 4, %s, %s,
                    1, %s, %s, %s, 1,
                    %s, 1, 0.00,
                    'O', 'N', 1, 'N',
                    1, 1, NOW()
                )
            """

            for idx, item in enumerate(processed_items, 1):
                movement_values = (
                    txn_id,
                    idx,
                    idx,
                    return_date,
                    prt_number,
                    item['item_id'],
                    item['item_id'],  # StkId_i
                    float(item['quantity']),
                    float(item['quantity'])
                )

                cursor.execute(movement_query, movement_values)

            # Commit transaction
            conn.commit()

            if verbose:
                print(f"Successfully created PRT: {prt_number}")

            return {
                'success': True,
                'prt_number': prt_number,
                'txn_id': txn_id,
                'supplier': supplier['name'],
                'return_date': return_date,
                'items_count': len(processed_items),
                'subtotal': float(subtotal),
                'total_returned': float(grand_total),
                'gr_reference': gr_reference,
                'qir_reference': qir_reference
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
        description='Create Purchase Return (PRT) in NexERP database'
    )

    parser.add_argument('--supplier-name', required=True, help='Supplier name')
    parser.add_argument('--return-date', required=True, help='Return date (YYYY-MM-DD)')
    parser.add_argument('--items', required=True, help='Items JSON array')
    parser.add_argument('--gr-reference', help='Goods receipt reference')
    parser.add_argument('--qir-reference', help='Quality inspection report reference')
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

    # Create PRT
    result = create_purchase_return(
        supplier_name=args.supplier_name,
        return_date=args.return_date,
        items=items,
        gr_reference=args.gr_reference,
        qir_reference=args.qir_reference,
        remark=args.remark,
        verbose=args.verbose
    )

    # Output
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result['success']:
            print(f"Purchase Return Created: {result['prt_number']}")
            print(f"  Supplier: {result['supplier']}")
            print(f"  Total Returned: RM {result['total_returned']:.2f}")
        else:
            print(f"Error: {result['error']}")
            sys.exit(1)


if __name__ == "__main__":
    main()
