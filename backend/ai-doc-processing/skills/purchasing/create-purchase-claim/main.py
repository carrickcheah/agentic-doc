#!/usr/bin/env python3
"""
Create Purchase Claim (PCL) Skill

Creates PCL record for price/quantity discrepancies with supplier.
Triggered by Discrepancy Report comparing invoice vs quotation.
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
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
    from lib.db_connection import get_db_connection
    from lib.fuzzy_match import find_supplier, find_product
    from lib.validators import validate_date, validate_amount, validate_quantity
    from lib.calculators import calculate_line_total

import pymysql


def generate_pcl_number(conn, claim_date: str) -> str:
    """Generate next PCL number for the given month."""
    cursor = conn.cursor()
    date_obj = datetime.strptime(claim_date, "%Y-%m-%d")
    year_suffix = date_obj.strftime("%y")
    month_suffix = date_obj.strftime("%m")
    prefix = f"PCL{year_suffix}{month_suffix}"
    
    query = """
        SELECT DocRef_v
        FROM tbl_pclaim_txn
        WHERE DocRef_v LIKE %s
        ORDER BY DocRef_v DESC
        LIMIT 1
    """
    
    cursor.execute(query, (f"{prefix}%",))
    result = cursor.fetchone()
    
    if result and result['DocRef_v']:
        try:
            sequence = int(result['DocRef_v'][-4:]) + 1
        except (ValueError, IndexError):
            sequence = 1
    else:
        sequence = 1
    
    return f"{prefix}{sequence:04d}"


def create_purchase_claim(
    supplier_name: str,
    claim_date: str,
    claim_type: str,
    items: List[Dict[str, Any]],
    invoice_reference: Optional[str] = None,
    description: Optional[str] = None,
    verbose: bool = False
) -> Dict[str, Any]:
    """Create purchase claim record in database."""
    
    try:
        # Validate date
        date_validation = validate_date(claim_date)
        if not date_validation['valid']:
            return {'success': False, 'error': date_validation['error']}
        
        # Find supplier
        if verbose:
            print(f"Searching for supplier: {supplier_name}")
        
        supplier = find_supplier(supplier_name)
        if not supplier:
            return {
                'success': False,
                'error': f"Supplier '{supplier_name}' not found"
            }
        
        supplier_id = supplier['supplier_id']
        if verbose:
            print(f"Found supplier: {supplier['name']} (ID: {supplier_id})")
        
        # Process items
        if not items or len(items) == 0:
            return {'success': False, 'error': 'Items array cannot be empty'}
        
        processed_items = []
        subtotal = Decimal('0.00')
        
        for idx, item in enumerate(items, 1):
            product_name = item.get('product_name', '')
            quantity = item.get('quantity', 0)
            claimed_amount = item.get('claimed_amount', 0)
            note = item.get('note', '')
            
            # Find product
            product = find_product(product_name)
            if not product:
                return {
                    'success': False,
                    'error': f"Product '{product_name}' not found (item #{idx})"
                }
            
            # Validate claimed amount
            amount_validation = validate_amount(claimed_amount)
            if not amount_validation['valid']:
                return {
                    'success': False,
                    'error': f"Invalid claimed amount for item #{idx}"
                }
            
            subtotal += Decimal(str(claimed_amount))
            
            processed_items.append({
                'item_id': product['item_id'],
                'product_name': product['name'],
                'quantity': quantity,
                'claimed_amount': Decimal(str(claimed_amount)),
                'note': note
            })
        
        grand_total = subtotal
        
        # Create database records
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            pcl_number = generate_pcl_number(conn, claim_date)
            
            if verbose:
                print(f"Creating PCL: {pcl_number}")
                print(f"  Type: {claim_type}")
                print(f"  Total Claim: RM {grand_total}")
            
            # Insert header
            header_query = """
                INSERT INTO tbl_pclaim_txn (
                    SiteId_i, LocId_i, SbaId_i, DocOba_i, DocSba_i, DocPrt_i,
                    SuppId_i, DocRef_v, SuppRef_v, TxnDate_dd,
                    SubTotal_d, GrandTotal_d, Allocated_d, Outstanding_d,
                    DocRemark_v, OwnerId_i, Status_c,
                    Locked_c, Void_c, Voided_i, TransId_i, UpdateKey_i, VoidId_i,
                    CreateId_i, UpdateId_i, CreateDate_dt, UpdateDate_dt
                ) VALUES (
                    1, 0, 1, 1, 1, 1,
                    %s, %s, %s, %s,
                    %s, %s, 0.00, %s,
                    %s, 1, 'A',
                    'N', 'N', 0, 1, 1, 0,
                    1, 1, NOW(), NOW()
                )
            """
            
            remark = f"{claim_type}. {description or ''}".strip('. ')
            if invoice_reference:
                remark = f"Invoice: {invoice_reference}. {remark}".strip('. ')
            
            header_values = (
                supplier_id,
                pcl_number,
                invoice_reference or '',
                claim_date,
                float(subtotal),
                float(grand_total),
                float(grand_total),
                remark
            )
            
            cursor.execute(header_query, header_values)
            txn_id = cursor.lastrowid
            
            if verbose:
                print(f"  Created header (TxnId: {txn_id})")
            
            # Insert items
            item_query = """
                INSERT INTO tbl_pclaim_item (
                    TxnId_i, RowId_i, ProwId_i, ParentId_i,
                    ItemId_i, StkId_i, ProdDescr_v, DocItm_i,
                    Batch_v, CurrId_i,
                    Qty_d, UomId_i, TxnQty_d, TxnuomId_i, TxnqtyDecimal_i,
                    ConvertQty_d, QtyDecimal_i, Note_v,
                    Price_d, PriceDecimal_i, ActualPrice_d,
                    LineTotal_d, HomeLineTotal_d,
                    StkCtrl_c, UpdateKey_i, Void_c,
                    TransId_i, UpdateId_i, UpdateDate_dt
                ) VALUES (
                    %s, %s, %s, 0,
                    %s, %s, %s, %s,
                    '', 1,
                    %s, 1, %s, 1, 2,
                    1.00, 2, %s,
                    %s, 2, %s,
                    %s, %s,
                    'Y', 1, 'N',
                    1, 1, NOW()
                )
            """
            
            for idx, item in enumerate(processed_items, 1):
                price_per_unit = item['claimed_amount'] / max(item['quantity'], 1)
                
                item_values = (
                    txn_id, idx, idx,
                    item['item_id'],
                    item['item_id'],
                    item['product_name'],
                    item['item_id'],
                    float(item['quantity']),
                    float(item['quantity']),
                    item['note'],
                    float(price_per_unit),
                    float(price_per_unit),
                    float(item['claimed_amount']),
                    float(item['claimed_amount'])
                )
                
                cursor.execute(item_query, item_values)
                
                if verbose:
                    print(f"  Added item {idx}: {item['product_name']} (Claim: RM {item['claimed_amount']})")
            
            conn.commit()
            
            if verbose:
                print(f"Successfully created PCL: {pcl_number}")
            
            return {
                'success': True,
                'pcl_number': pcl_number,
                'txn_id': txn_id,
                'supplier': supplier['name'],
                'claim_date': claim_date,
                'claim_type': claim_type,
                'claim_amount': float(grand_total),
                'invoice_reference': invoice_reference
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
        description='Create Purchase Claim (PCL) in NexERP database'
    )
    
    parser.add_argument('--supplier-name', required=True, help='Supplier name')
    parser.add_argument('--claim-date', required=True, help='Claim date (YYYY-MM-DD)')
    parser.add_argument('--claim-type', required=True, help='Claim type (price_difference, quantity_shortage, etc.)')
    parser.add_argument('--items', required=True, help='Items JSON array')
    parser.add_argument('--invoice-reference', help='Invoice reference')
    parser.add_argument('--description', help='Claim description')
    parser.add_argument('--json', action='store_true', help='Output as JSON')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')
    
    args = parser.parse_args()
    
    try:
        items = json.loads(args.items)
        if not isinstance(items, list):
            print(json.dumps({'success': False, 'error': 'Items must be a JSON array'}))
            sys.exit(1)
    except json.JSONDecodeError as e:
        print(json.dumps({'success': False, 'error': f'Invalid JSON: {str(e)}'}))
        sys.exit(1)
    
    result = create_purchase_claim(
        supplier_name=args.supplier_name,
        claim_date=args.claim_date,
        claim_type=args.claim_type,
        items=items,
        invoice_reference=args.invoice_reference,
        description=args.description,
        verbose=args.verbose
    )
    
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result['success']:
            print(f"Purchase Claim Created: {result['pcl_number']}")
            print(f"  Supplier: {result['supplier']}")
            print(f"  Claim Amount: RM {result['claim_amount']:.2f}")
        else:
            print(f"Error: {result['error']}")
            sys.exit(1)


if __name__ == "__main__":
    main()
