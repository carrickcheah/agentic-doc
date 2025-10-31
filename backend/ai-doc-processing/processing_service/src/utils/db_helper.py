"""Database helper for supplier/customer verification.

Provides functions to check if a company exists in the database
as a supplier or customer. Used by Database Agent for document classification.
"""

import pymysql
import os
from typing import Dict, Any
from pathlib import Path
import sys

# Add parent directory to path for .env loading
BACKEND_PATH = Path(__file__).parent.parent
sys.path.insert(0, str(BACKEND_PATH))

try:
    from dotenv import load_dotenv
    env_file = BACKEND_PATH / ".env"
    if env_file.exists():
        load_dotenv(dotenv_path=env_file)
except ImportError:
    pass


def get_db_connection():
    """Get MariaDB database connection.

    Returns:
        pymysql.Connection: Active database connection

    Raises:
        pymysql.Error: If connection fails
    """
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "carrickc"),
        user=os.getenv("DB_USER", "myuser"),
        password=os.getenv("DB_PASSWORD", "mypassword"),
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor
    )


async def check_supplier(supplier_name: str) -> Dict[str, Any]:
    """Check if company exists in supplier table.

    Performs fuzzy matching using SQL LIKE to handle variations
    in company names (e.g., "Dell" matches "Dell Malaysia Sdn Bhd").

    Args:
        supplier_name: Company name to search for

    Returns:
        If found:
            {
                "found": True,
                "supplier_id": 42,
                "name": "Dell Malaysia Sdn Bhd"
            }
        If not found:
            {"found": False}

    Example:
        >>> result = await check_supplier("Dell")
        >>> print(result)
        {"found": True, "supplier_id": 42, "name": "Dell Malaysia Sdn Bhd"}
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # Fuzzy search with LIKE - matches partial names
        # Status_i = 1 means active supplier
        query = """
            SELECT SuppId_i, SuppName_v
            FROM tbl_supplier
            WHERE SuppName_v LIKE %s AND Status_i = 1
            ORDER BY SuppName_v ASC
            LIMIT 1
        """

        cursor.execute(query, (f'%{supplier_name}%',))
        result = cursor.fetchone()

        if result:
            return {
                'found': True,
                'supplier_id': result['SuppId_i'],
                'name': result['SuppName_v']
            }
        else:
            return {'found': False}
    finally:
        conn.close()


async def check_customer(customer_name: str) -> Dict[str, Any]:
    """Check if company exists in customer table.

    Performs fuzzy matching using SQL LIKE to handle variations
    in company names.

    Args:
        customer_name: Company name to search for

    Returns:
        If found:
            {
                "found": True,
                "customer_id": 123,
                "name": "QQ Superstore Sdn Bhd"
            }
        If not found:
            {"found": False}

    Example:
        >>> result = await check_customer("QQ Superstore")
        >>> print(result)
        {"found": True, "customer_id": 123, "name": "QQ Superstore Sdn Bhd"}
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # Fuzzy search with LIKE
        # Status_i = 1 means active customer
        query = """
            SELECT CustId_i, CustName_v
            FROM tbl_customer
            WHERE CustName_v LIKE %s AND Status_i = 1
            ORDER BY CustName_v ASC
            LIMIT 1
        """

        cursor.execute(query, (f'%{customer_name}%',))
        result = cursor.fetchone()

        if result:
            return {
                'found': True,
                'customer_id': result['CustId_i'],
                'name': result['CustName_v']
            }
        else:
            return {'found': False}
    finally:
        conn.close()


def test_db_connection() -> Dict[str, Any]:
    """Test database connection and table access.

    Returns:
        {
            "success": True,
            "message": "Connected successfully",
            "supplier_count": 10,
            "customer_count": 25
        }
        or
        {
            "success": False,
            "error": "Connection failed: ..."
        }
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Count suppliers
        cursor.execute("SELECT COUNT(*) as count FROM tbl_supplier WHERE Status_i = 1")
        supplier_count = cursor.fetchone()['count']

        # Count customers
        cursor.execute("SELECT COUNT(*) as count FROM tbl_customer WHERE Status_i = 1")
        customer_count = cursor.fetchone()['count']

        conn.close()

        return {
            'success': True,
            'message': 'Connected successfully',
            'supplier_count': supplier_count,
            'customer_count': customer_count
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e)
        }


if __name__ == "__main__":
    # Test the connection
    import asyncio

    async def test():
        print("Testing database connection...")
        result = test_db_connection()
        print(f"Connection test: {result}")

        if result.get('success'):
            print("\nTesting supplier lookup...")
            supplier = await check_supplier("Dell")
            print(f"Supplier search 'Dell': {supplier}")

            print("\nTesting customer lookup...")
            customer = await check_customer("QQ")
            print(f"Customer search 'QQ': {customer}")

    asyncio.run(test())
