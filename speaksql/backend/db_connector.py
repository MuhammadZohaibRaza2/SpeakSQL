"""
Database connector module for PostgreSQL and MongoDB.
Handles connection, schema extraction, and query execution.
"""

import psycopg2
import psycopg2.extras
from pymongo import MongoClient
from typing import Any


class PostgresConnector:
    """Handles PostgreSQL connections, schema introspection, and query execution."""

    def __init__(self, connection_string: str):
        self.connection_string = connection_string
        self.conn = None

    def connect(self) -> dict:
        """Establish connection and return status."""
        try:
            self.conn = psycopg2.connect(self.connection_string)
            self.conn.autocommit = False
            db_name = self.conn.info.dbname
            return {"success": True, "message": f"Connected to PostgreSQL database: {db_name}", "db_name": db_name}
        except Exception as e:
            return {"success": False, "message": f"Connection failed: {str(e)}"}

    def disconnect(self):
        """Close the connection."""
        if self.conn:
            self.conn.close()
            self.conn = None

    def fetch_schema(self) -> dict:
        """
        Auto-fetch the full database schema using information_schema.
        Returns a dict of tables with their columns, types, and constraints.
        """
        if not self.conn:
            return {}

        schema = {}
        try:
            cur = self.conn.cursor()

            # Get all tables in the public schema
            cur.execute("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_type = 'BASE TABLE'
                ORDER BY table_name;
            """)
            tables = [row[0] for row in cur.fetchall()]

            for table in tables:
                # Get columns with types
                cur.execute("""
                    SELECT column_name, data_type, is_nullable, column_default
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = %s
                    ORDER BY ordinal_position;
                """, (table,))
                columns = []
                for col in cur.fetchall():
                    columns.append({
                        "name": col[0],
                        "type": col[1],
                        "nullable": col[2] == "YES",
                        "default": col[3],
                    })

                # Get primary keys
                cur.execute("""
                    SELECT kcu.column_name
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.key_column_usage kcu
                        ON tc.constraint_name = kcu.constraint_name
                    WHERE tc.table_schema = 'public'
                      AND tc.table_name = %s
                      AND tc.constraint_type = 'PRIMARY KEY';
                """, (table,))
                primary_keys = [row[0] for row in cur.fetchall()]

                # Get foreign keys
                cur.execute("""
                    SELECT
                        kcu.column_name,
                        ccu.table_name AS foreign_table,
                        ccu.column_name AS foreign_column
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.key_column_usage kcu
                        ON tc.constraint_name = kcu.constraint_name
                    JOIN information_schema.constraint_column_usage ccu
                        ON tc.constraint_name = ccu.constraint_name
                    WHERE tc.table_schema = 'public'
                      AND tc.table_name = %s
                      AND tc.constraint_type = 'FOREIGN KEY';
                """, (table,))
                foreign_keys = []
                for fk in cur.fetchall():
                    foreign_keys.append({
                        "column": fk[0],
                        "references_table": fk[1],
                        "references_column": fk[2],
                    })

                schema[table] = {
                    "columns": columns,
                    "primary_keys": primary_keys,
                    "foreign_keys": foreign_keys,
                }

            cur.close()
        except Exception as e:
            print(f"Schema fetch error: {e}")

        return schema

    def schema_to_ddl(self, schema: dict) -> str:
        """Convert the schema dict to SQL CREATE TABLE statements for the model prompt."""
        ddl_parts = []
        for table_name, info in schema.items():
            col_defs = []
            for col in info["columns"]:
                col_type = col["type"].upper()
                col_def = f'  "{col["name"]}" {col_type}'
                if col["name"] in info["primary_keys"]:
                    col_def += " PRIMARY KEY"
                if not col["nullable"] and col["name"] not in info["primary_keys"]:
                    col_def += " NOT NULL"
                col_defs.append(col_def)

            for fk in info["foreign_keys"]:
                col_defs.append(
                    f'  FOREIGN KEY ("{fk["column"]}") REFERENCES {fk["references_table"]}("{fk["references_column"]}")'
                )

            ddl = f"CREATE TABLE {table_name} (\n" + ",\n".join(col_defs) + "\n);"
            ddl_parts.append(ddl)

        return "\n\n".join(ddl_parts)

    def execute_query(self, sql: str) -> dict:
        """Execute a SQL query and return results."""
        if not self.conn:
            return {"success": False, "error": "Not connected"}

        try:
            cur = self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cur.execute(sql)

            # Check if it's a SELECT-like query that returns rows
            if cur.description:
                columns = [desc[0] for desc in cur.description]
                rows = [dict(row) for row in cur.fetchall()]
                self.conn.commit()
                return {
                    "success": True,
                    "columns": columns,
                    "rows": rows,
                    "row_count": len(rows),
                }
            else:
                affected = cur.rowcount
                self.conn.commit()
                return {
                    "success": True,
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                    "affected_rows": affected,
                    "message": f"Query executed successfully. {affected} row(s) affected.",
                }
        except Exception as e:
            self.conn.rollback()
            return {"success": False, "error": str(e)}


class MongoConnector:
    """Handles MongoDB connections, schema sampling, and query execution."""

    def __init__(self, connection_string: str):
        self.connection_string = connection_string
        self.client = None
        self.db = None

    def connect(self) -> dict:
        """Establish connection and return status."""
        try:
            self.client = MongoClient(self.connection_string, serverSelectionTimeoutMS=5000)
            # Force a connection check
            self.client.admin.command("ping")

            # Extract database name from connection string
            db_name = self.client.get_default_database()
            if db_name is None:
                # Try to get from URI
                from urllib.parse import urlparse
                parsed = urlparse(self.connection_string)
                db_path = parsed.path.lstrip("/")
                if db_path:
                    db_name = self.client[db_path]
                else:
                    # List available databases and pick the first non-system one
                    dbs = [d for d in self.client.list_database_names() if d not in ("admin", "config", "local")]
                    if dbs:
                        db_name = self.client[dbs[0]]
                    else:
                        return {"success": False, "message": "No user databases found. Please specify a database in the connection string."}

            self.db = db_name if hasattr(db_name, "name") else self.client[str(db_name)]
            return {"success": True, "message": f"Connected to MongoDB database: {self.db.name}", "db_name": self.db.name}
        except Exception as e:
            return {"success": False, "message": f"Connection failed: {str(e)}"}

    def disconnect(self):
        """Close the connection."""
        if self.client:
            self.client.close()
            self.client = None
            self.db = None

    def fetch_schema(self) -> dict:
        """
        Sample documents from each collection to infer schema.
        Returns a dict of collections with their inferred fields.
        """
        if self.db is None:
            return {}

        schema = {}
        try:
            collections = self.db.list_collection_names()
            for coll_name in collections:
                coll = self.db[coll_name]
                # Sample up to 100 documents to infer fields
                sample = list(coll.find().limit(100))

                fields = {}
                for doc in sample:
                    for key, value in doc.items():
                        if key not in fields:
                            fields[key] = type(value).__name__

                columns = [{"name": k, "type": v, "nullable": True, "default": None} for k, v in fields.items()]

                schema[coll_name] = {
                    "columns": columns,
                    "primary_keys": ["_id"] if "_id" in fields else [],
                    "foreign_keys": [],
                }
        except Exception as e:
            print(f"Schema fetch error: {e}")

        return schema

    def schema_to_ddl(self, schema: dict) -> str:
        """Convert MongoDB schema to a pseudo-DDL for the model prompt."""
        ddl_parts = []
        for coll_name, info in schema.items():
            col_defs = []
            for col in info["columns"]:
                col_def = f'  "{col["name"]}" {col["type"].upper()}'
                if col["name"] in info["primary_keys"]:
                    col_def += " PRIMARY KEY"
                col_defs.append(col_def)

            ddl = f"-- MongoDB Collection\nCREATE TABLE {coll_name} (\n" + ",\n".join(col_defs) + "\n);"
            ddl_parts.append(ddl)

        return "\n\n".join(ddl_parts)

    def execute_query(self, query_str: str) -> dict:
        """
        Execute a MongoDB query. Since the model generates SQL,
        we attempt to parse simple SQL patterns into MongoDB operations.
        For a real implementation, you'd use a SQL-to-MongoDB translator.
        """
        if self.db is None:
            return {"success": False, "error": "Not connected"}

        try:
            # For MongoDB, we'll return the SQL and note that direct execution
            # would require a SQL-to-MongoDB translator
            return {
                "success": True,
                "columns": ["info"],
                "rows": [{"info": f"Generated query for MongoDB. Direct SQL execution on MongoDB requires a translator. Query: {query_str}"}],
                "row_count": 1,
                "message": "MongoDB mode: SQL generated but not executed directly. Use a MongoDB driver for execution.",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}
