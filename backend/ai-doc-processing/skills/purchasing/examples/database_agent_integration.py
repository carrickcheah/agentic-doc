#!/usr/bin/env python3
"""
Database Agent Integration Example

Demonstrates how the Database Agent uses purchasing skills after
Document Agent extracts data from uploaded invoice images.
"""

import json
import subprocess
from pathlib import Path
from typing import Dict, Any


class DatabaseAgentExample:
    """Example Database Agent that processes extracted document data."""

    def __init__(self):
        self.skills_path = Path(__file__).parent.parent
        self.company_name = "Carrickc Emart Sdn Bhd"

    def classify_document(self, extracted_data: Dict[str, Any]) -> str:
        """Classify document type based on issuer and recipient.

        Args:
            extracted_data: Data from Document Agent

        Returns:
            Document type: 'vendor_invoice', 'purchase_order', or 'unknown'
        """
        issuer = extracted_data.get("issuer", "")
        recipient = extracted_data.get("recipient", "")
        doc_title = extracted_data.get("document_title", "").upper()

        # Check if we are the issuer (self-issued = PO)
        if self.company_name.upper() in issuer.upper():
            if "PO" in doc_title or "PURCHASE ORDER" in doc_title:
                return "purchase_order"

        # Check if we are the recipient (received from supplier = vendor invoice)
        if self.company_name.upper() in recipient.upper():
            if "INVOICE" in doc_title or "BILL" in doc_title:
                return "vendor_invoice"

        # Fallback: check document type hint
        doc_type_hint = extracted_data.get("document_type_hint", "")
        if "invoice" in doc_type_hint.lower():
            return "vendor_invoice"
        elif "purchase" in doc_type_hint.lower() or "po" in doc_type_hint.lower():
            return "purchase_order"

        return "unknown"

    def call_skill(self, skill_name: str, args: list) -> Dict[str, Any]:
        """Execute a purchasing skill via subprocess.

        Args:
            skill_name: Name of skill directory
            args: List of command-line arguments

        Returns:
            Parsed JSON response from skill
        """
        skill_path = self.skills_path / skill_name / "main.py"

        cmd = ["python3", str(skill_path)] + args + ["--json"]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
                cwd=self.skills_path.parent
            )

            if result.stdout:
                return json.loads(result.stdout)
            else:
                return {
                    'success': False,
                    'error': f'No output from skill: {result.stderr}'
                }
        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'error': 'Skill execution timeout (10s)'
            }
        except json.JSONDecodeError as e:
            return {
                'success': False,
                'error': f'Invalid JSON from skill: {str(e)}'
            }
        except Exception as e:
            return {
                'success': False,
                'error': f'Skill execution error: {str(e)}'
            }

    def process_vendor_invoice(self, extracted_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process vendor invoice using create-vendor-invoice skill.

        Args:
            extracted_data: Extracted document data

        Returns:
            Result from skill execution
        """
        # Prepare items JSON
        items = []
        for item in extracted_data.get("line_items", []):
            items.append({
                "product_name": item.get("description", ""),
                "quantity": item.get("quantity", 0),
                "unit_price": item.get("unit_price", 0),
                "discount": item.get("discount", 0),
                "remark": item.get("remark", "")
            })

        items_json = json.dumps(items)

        # Build command arguments
        args = [
            "--supplier-name", extracted_data.get("issuer", ""),
            "--invoice-date", extracted_data.get("document_date", ""),
            "--items", items_json
        ]

        # Optional fields
        if "document_number" in extracted_data:
            args.extend(["--supplier-ref", extracted_data["document_number"]])

        if "notes" in extracted_data:
            args.extend(["--remark", extracted_data["notes"]])

        if "tax_rate" in extracted_data:
            args.extend(["--tax-rate", str(extracted_data["tax_rate"])])

        # Execute skill
        result = self.call_skill("create-vendor-invoice", args)

        return result

    def process_purchase_order(self, extracted_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process purchase order using create-purchase-order skill.

        Args:
            extracted_data: Extracted document data

        Returns:
            Result from skill execution
        """
        # Prepare items JSON
        items = []
        for item in extracted_data.get("line_items", []):
            items.append({
                "product_name": item.get("description", ""),
                "quantity": item.get("quantity", 0),
                "unit_price": item.get("unit_price", 0),
                "discount": item.get("discount", 0),
                "remark": item.get("remark", "")
            })

        items_json = json.dumps(items)

        # Build command arguments
        # Note: For PO, recipient is the supplier (who will receive the order)
        args = [
            "--supplier-name", extracted_data.get("recipient", ""),
            "--order-date", extracted_data.get("document_date", ""),
            "--items", items_json
        ]

        # Optional fields
        if "expiry_date" in extracted_data:
            args.extend(["--expiry-date", extracted_data["expiry_date"]])

        if "document_number" in extracted_data:
            args.extend(["--supplier-ref", extracted_data["document_number"]])

        if "notes" in extracted_data:
            args.extend(["--remark", extracted_data["notes"]])

        if "tax_rate" in extracted_data:
            args.extend(["--tax-rate", str(extracted_data["tax_rate"])])

        # Execute skill
        result = self.call_skill("create-purchase-order", args)

        return result

    def process_document(self, extracted_data: Dict[str, Any]) -> Dict[str, Any]:
        """Main entry point: Process extracted document data.

        Args:
            extracted_data: Data extracted by Document Agent

        Returns:
            Processing result with status and details
        """
        # Step 1: Classify document
        doc_type = self.classify_document(extracted_data)

        print(f"Document classified as: {doc_type}")
        print(f"  Issuer: {extracted_data.get('issuer')}")
        print(f"  Recipient: {extracted_data.get('recipient')}")
        print(f"  Date: {extracted_data.get('document_date')}")
        print(f"  Items: {len(extracted_data.get('line_items', []))}")

        # Step 2: Call appropriate skill
        if doc_type == "vendor_invoice":
            print("\nProcessing as vendor invoice...")
            result = self.process_vendor_invoice(extracted_data)

        elif doc_type == "purchase_order":
            print("\nProcessing as purchase order...")
            result = self.process_purchase_order(extracted_data)

        else:
            return {
                'success': False,
                'error': f'Unknown document type: {doc_type}',
                'classification': doc_type
            }

        # Step 3: Return result
        return result


def main():
    """Run example integration scenarios."""
    print("=" * 70)
    print("DATABASE AGENT INTEGRATION EXAMPLE")
    print("=" * 70)

    agent = DatabaseAgentExample()

    # =================================================================
    # Scenario 1: Vendor Invoice from Supplier
    # =================================================================
    print("\n" + "─" * 70)
    print("SCENARIO 1: Vendor Invoice from Supplier")
    print("─" * 70)

    vendor_invoice_data = {
        "issuer": "ACTION BOLT & NUTS SDN BHD",
        "recipient": "Carrickc Emart Sdn Bhd",
        "document_title": "TAX INVOICE",
        "document_number": "INV-2025-12345",
        "document_date": "2025-10-27",
        "line_items": [
            {
                "description": "WIRE D1.2-L105.8",
                "quantity": 50,
                "unit_price": 8.50,
                "discount": 0
            },
            {
                "description": "WIRE D1.6-L200",
                "quantity": 30,
                "unit_price": 12.00,
                "discount": 5
            }
        ],
        "notes": "Urgent delivery - partial shipment",
        "document_type_hint": "purchase_invoice"
    }

    result1 = agent.process_document(vendor_invoice_data)

    print("\nResult:")
    print(json.dumps(result1, indent=2))

    if result1.get("success"):
        print(f"\n✓ SUCCESS: Invoice {result1['invoice_number']} created")
        print(f"  Grand Total: RM {result1['grand_total']:.2f}")

    # =================================================================
    # Scenario 2: Purchase Order to Supplier
    # =================================================================
    print("\n" + "─" * 70)
    print("SCENARIO 2: Purchase Order to Supplier")
    print("─" * 70)

    purchase_order_data = {
        "issuer": "Carrickc Emart Sdn Bhd",
        "recipient": "NINGBO METALWIRE PRODUCTS CO.,LTD",
        "document_title": "PURCHASE ORDER",
        "document_number": "REF-PO-2025-XYZ",
        "document_date": "2025-10-27",
        "expiry_date": "2025-11-30",
        "line_items": [
            {
                "description": "WIRE MESH 14MM",
                "quantity": 500,
                "unit_price": 6.50,
                "discount": 0
            }
        ],
        "notes": "Required delivery by end of November",
        "document_type_hint": "purchase_order"
    }

    result2 = agent.process_document(purchase_order_data)

    print("\nResult:")
    print(json.dumps(result2, indent=2))

    if result2.get("success"):
        print(f"\n✓ SUCCESS: PO {result2['po_number']} created")
        print(f"  Grand Total: RM {result2['grand_total']:.2f}")
        print(f"  Status: {result2['status']}")

    # =================================================================
    # Scenario 3: Error Handling - Invalid Supplier
    # =================================================================
    print("\n" + "─" * 70)
    print("SCENARIO 3: Error Handling - Invalid Supplier")
    print("─" * 70)

    invalid_invoice_data = {
        "issuer": "NONEXISTENT SUPPLIER XYZ",
        "recipient": "Carrickc Emart Sdn Bhd",
        "document_title": "INVOICE",
        "document_date": "2025-10-27",
        "line_items": [
            {
                "description": "TEST PRODUCT",
                "quantity": 1,
                "unit_price": 10.00
            }
        ],
        "document_type_hint": "purchase_invoice"
    }

    result3 = agent.process_document(invalid_invoice_data)

    print("\nResult:")
    print(json.dumps(result3, indent=2))

    if not result3.get("success"):
        print(f"\n✗ ERROR: {result3['error']}")
        if 'suggestion' in result3:
            print(f"  Suggestion: {result3['suggestion']}")

    print("\n" + "=" * 70)
    print("INTEGRATION EXAMPLES COMPLETED")
    print("=" * 70)


if __name__ == "__main__":
    main()
