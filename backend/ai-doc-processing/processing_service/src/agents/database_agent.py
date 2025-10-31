"""Database Agent - Document verification and database operations coordinator.

This agent uses Claude Agent SDK with MCP tools to:
1. Verify document issuer against database (supplier/customer/self)
2. Apply business logic for correct classification
3. Route to appropriate skill for database insertion via Bash tool

Uses MCP for verification queries and Bash for running Skills.
"""

import json
from pathlib import Path
from typing import Optional, Dict, Any
from claude_agent_sdk import ClaudeSDKClient, AssistantMessage, TextBlock, ToolUseBlock


class DatabaseAgent:
    """Agent specialized in document verification and database operations.

    Uses Agent SDK with:
    - MCP tools for database verification (check suppliers/customers)
    - Bash tool for running CLI skills (create-purchase-invoice, etc.)
    - Read tool for reading SKILL.md documentation

    Example:
        >>> agent = DatabaseAgent()
        >>> await agent.connect()
        >>> result = await agent.process_document(extracted_data)
        >>> print(result)
        {"success": True, "record_id": "INV2510001", "document_type": "purchase_invoice"}
    """

    def __init__(self):
        """Initialize Database Agent."""
        self.client: Optional[ClaudeSDKClient] = None
        self.options = self._get_options()

        # Your company name variations for self-identification
        self.your_company_names = [
            "Carrickc Emart Sdn Bhd",
            "Carrickc Emart",
            "Carrickc",
            "Emart Sdn Bhd"
        ]

    def _get_options(self):
        """Get agent configuration with MCP and Skills access.

        Returns:
            ClaudeAgentOptions: Configuration with MCP server and tools
        """
        from .agent_configs import get_database_agent_options
        return get_database_agent_options()

    async def connect(self):
        """Connect the agent client and MCP server."""
        if not self.client:
            self.client = ClaudeSDKClient(self.options)
            await self.client.connect()
            print("[DATABASE AGENT] Connected successfully (MCP + Skills)")

    async def process_document(self, extracted_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process extracted document data through verification and database save.

        Workflow:
        1. Classify document type (purchase vs sales)
        2. Save to database using skills
        3. Return success with record ID

        Args:
            extracted_data: Output from Document Agent containing extracted_fields

        Returns:
            SUCCESS:
            {
                "success": True,
                "document_type": "purchase_invoice",
                "record_id": "PI2510001",
                "invoice_number": "PI2510001",
                "message": "Purchase invoice PI2510001 created successfully"
            }

            FAILURE:
            {
                "success": False,
                "error": "Failed to create invoice: ...",
                "message": "Database save failed"
            }
        """
        if not self.client:
            await self.connect()

        fields = extracted_data.get('extracted_fields', {})

        if not fields:
            return {
                'success': False,
                'error': 'No extracted fields available'
            }

        print(f"[DATABASE AGENT] Processing document...")
        print(f"[DATABASE AGENT] Issuer: {fields.get('issuer')}")
        print(f"[DATABASE AGENT] Recipient: {fields.get('recipient')}")

        # 1. Classify document type
        issuer = fields.get('issuer', '')
        is_your_company = any(name.lower() in issuer.lower() for name in self.your_company_names)

        if is_your_company:
            doc_type = "sales_invoice"
        else:
            doc_type = "purchase_invoice"

        print(f"[DATABASE AGENT] Classified as: {doc_type}")

        # 2. Save to database using skill
        if doc_type == "purchase_invoice":
            result = await self._save_purchase_invoice(fields)
        else:
            # Sales invoice not implemented yet
            result = {
                'success': False,
                'error': 'Sales invoice creation not implemented yet',
                'document_type': doc_type
            }

        return result

    def _build_context_prompt(self, fields: Dict, document_hint: str = None) -> str:
        """Build prompt for agent with extracted data and instructions.

        Args:
            fields: Extracted fields from document
            document_hint: Optional hint about document type

        Returns:
            Formatted prompt string
        """
        your_company_list = "\n".join(f"- {name}" for name in self.your_company_names)

        prompt = f"""You are a Document Classification Agent. Your ONLY job is to classify this document and return JSON.

**Extracted Data:**
{json.dumps(fields, indent=2)}

**Document Type Hint:** {document_hint or "invoice"}

**Your Company Names:**
{your_company_list}

**Simple Classification Rules:**
1. If issuer is one of YOUR company names → document_type = "sales_invoice" (you issued it)
2. If issuer is NOT your company → document_type = "purchase_invoice" (supplier sent it to you)

**Your Task:**
Return ONLY this JSON (no other text):

```json
{{
  "success": true,
  "document_type": "purchase_invoice",
  "supplier_name": "{fields.get('issuer', 'Unknown')}",
  "needs_verification": true,
  "extracted_data": {json.dumps(fields)},
  "message": "Document extracted successfully - please verify supplier details"
}}
```

Replace values accordingly. If issuer is YOUR company, change document_type to "sales_invoice".

Return ONLY the JSON. No explanation. No tools. Just JSON.
"""
        return prompt

    async def _handle_agent_response(self) -> Dict[str, Any]:
        """Handle agent response and tool executions.

        Returns:
            Final result from skill execution or error
        """
        final_result = None

        async for message in self.client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        # Agent is explaining something
                        print(f"[DATABASE AGENT] {block.text[:200]}")

                        # Try to parse as JSON result
                        try:
                            if "{" in block.text and "}" in block.text:
                                json_start = block.text.index("{")
                                json_end = block.text.rindex("}") + 1
                                potential_json = block.text[json_start:json_end]
                                parsed = json.loads(potential_json)

                                # If it has success/error, it's a final result
                                if 'success' in parsed or 'error' in parsed:
                                    final_result = parsed
                        except:
                            pass

                    elif isinstance(block, ToolUseBlock):
                        # Agent is using a tool (MCP or Bash)
                        tool_name = block.name
                        tool_input = block.input

                        print(f"[DATABASE AGENT] Tool use: {tool_name}")

                        # The SDK will automatically execute the tool
                        # We just need to wait for the result

        # If no result found in text blocks, return error
        if not final_result:
            return {
                'success': False,
                'error': 'Agent did not return a final result'
            }

        return final_result

    async def _save_purchase_invoice(self, fields: Dict[str, Any]) -> Dict[str, Any]:
        """Save purchase invoice to database using create-invoice skill.

        Args:
            fields: Extracted fields from Document Agent

        Returns:
            Success/failure result from skill
        """
        import subprocess
        from pathlib import Path

        # Get backend path (skills are in backend/skills/)
        backend_path = Path(__file__).parent.parent.parent.parent
        skill_path = backend_path / "skills" / "purchasing" / "create-purchase-invoice" / "main.py"

        # Extract supplier and invoice info
        supplier_name = fields.get('issuer', 'Unknown Supplier')
        invoice_date = fields.get('date', '')
        supplier_ref = fields.get('document_number', '')
        remark = "Auto-created from document upload"

        # Prepare line items in JSON format for CLI
        items = fields.get('items', [])
        items_json = []
        for item in items:
            items_json.append({
                "product_name": item.get('description', 'Unknown Item'),
                "quantity": float(item.get('quantity', 1) or 1),
                "unit_price": float(item.get('unit_price', 0) or 0)
            })

        print(f"[DATABASE AGENT] Calling create-invoice skill...")
        print(f"[DATABASE AGENT] Supplier: {supplier_name}")
        print(f"[DATABASE AGENT] Invoice Date: {invoice_date}")
        print(f"[DATABASE AGENT] Items: {len(items_json)} line items")

        try:
            # Build CLI command arguments
            cmd = [
                'python3',
                str(skill_path),
                '--supplier-name', supplier_name,
                '--invoice-date', invoice_date,
                '--items', json.dumps(items_json),
                '--json'  # Request JSON output
            ]

            # Add optional fields if present
            if supplier_ref:
                cmd.extend(['--supplier-ref', supplier_ref])
            if remark:
                cmd.extend(['--remark', remark])

            # Call skill via subprocess
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )

            # Parse skill output
            if result.returncode == 0:
                skill_result = json.loads(result.stdout)
                invoice_num = skill_result.get('invoice_number')
                status_flag = skill_result.get('status', 'success')

                if status_flag == 'warning':
                    print(f"[DATABASE AGENT] Invoice created with warnings: {invoice_num}")
                else:
                    print(f"[DATABASE AGENT] Invoice created: {invoice_num}")

                # Return in expected format with fuzzy match info
                return {
                    'success': True,
                    'document_type': 'purchase_invoice',
                    'record_id': invoice_num,
                    'invoice_number': invoice_num,
                    'txn_id': skill_result.get('txn_id'),
                    'status': status_flag,
                    'fuzzy_matches': skill_result.get('fuzzy_matches', []),
                    'message': skill_result.get('message', 'Invoice created successfully')
                }
            else:
                error_msg = result.stderr or result.stdout or "Skill execution failed"
                print(f"[DATABASE AGENT] Skill error: {error_msg}")
                return {
                    'success': False,
                    'error': error_msg,
                    'message': f'Failed to create purchase invoice: {error_msg}'
                }

        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'error': 'Skill execution timed out',
                'message': 'Database operation timed out after 30 seconds'
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'message': f'Error calling skill: {str(e)}'
            }

    def _log_processing(
        self,
        s3_key: str,
        filename: str,
        extracted_data: Dict,
        db_result: Dict,
        processing_time_ms: int = None,
        tokens_used: int = None,
        cost: float = None
    ):
        """Write processing log to database.

        Args:
            s3_key: S3 object key
            filename: Original filename
            extracted_data: Full extraction result from Document Agent
            db_result: Result from database save operation
            processing_time_ms: Processing time in milliseconds
            tokens_used: Total tokens used
            cost: Total cost in dollars
        """
        try:
            from ..config.settings import settings
            import pymysql

            # Determine status code
            if db_result.get('success'):
                if db_result.get('status') == 'warning':
                    status = 'W'  # Warning - fuzzy matches present
                else:
                    status = 'S'  # Success
            else:
                status = 'F'  # Failed

            # Extract values
            doc_type = db_result.get('document_type')
            record_id = db_result.get('record_id')
            confidence = extracted_data.get('confidence')
            error_msg = db_result.get('error') or db_result.get('message')
            fuzzy_matches = db_result.get('fuzzy_matches', [])

            # Connect to database
            conn = pymysql.connect(
                host=settings.db_host,
                port=settings.db_port,
                user=settings.db_user,
                password=settings.db_password,
                database=settings.db_name,
                cursorclass=pymysql.cursors.DictCursor
            )

            try:
                cursor = conn.cursor()

                query = """
                    INSERT INTO tbl_document_processing_log (
                        S3Key_v, Filename_v, ProcessedAt_dt, Status_c,
                        DocumentType_v, RecordId_v, Confidence_f, ErrorMessage_t,
                        FuzzyMatches_j, ExtractedData_j, ProcessingTime_i,
                        TokensUsed_i, Cost_d
                    ) VALUES (
                        %s, %s, NOW(), %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s
                    )
                """

                cursor.execute(query, (
                    s3_key,
                    filename,
                    status,
                    doc_type,
                    record_id,
                    confidence,
                    error_msg,
                    json.dumps(fuzzy_matches) if fuzzy_matches else None,
                    json.dumps(extracted_data),
                    processing_time_ms,
                    tokens_used,
                    cost
                ))

                conn.commit()
                print(f"[DATABASE AGENT] Logged processing: status={status}, record={record_id}")

            finally:
                conn.close()

        except Exception as e:
            print(f"[DATABASE AGENT] Warning: Failed to write processing log: {e}")

    async def disconnect(self):
        """Disconnect the agent and MCP server gracefully."""
        if self.client:
            try:
                await self.client.disconnect()
                print("[DATABASE AGENT] Disconnected")
            except Exception as e:
                print(f"[DATABASE AGENT] Warning: Error during disconnect: {e}")


# Module exports
__all__ = ["DatabaseAgent"]
