"""Regenerate schema_mysql.sql from the ORM models: python -m app.database.schema_dump"""
from pathlib import Path

from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.database.session import Base
import app.models.entities  # noqa: F401

OUT = Path(__file__).parent / "schema_mysql.sql"
HEADER = OUT.read_text().split("SET FOREIGN_KEY_CHECKS = 0;")[0] if OUT.exists() else ""


def main() -> None:
    d = mysql.dialect()
    parts = [HEADER, "SET FOREIGN_KEY_CHECKS = 0;\n"]
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=d)).strip()
        ddl = ddl.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1)
        parts.append(f"-- {'-' * 64} {table.name}\n{ddl} ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;\n")
        for idx in table.indexes:
            parts.append(str(CreateIndex(idx).compile(dialect=d)).strip() + ";")
        parts.append("")
    parts.append("SET FOREIGN_KEY_CHECKS = 1;")
    OUT.write_text("\n".join(parts))
    print(f"wrote {OUT} ({len(Base.metadata.sorted_tables)} tables)")


if __name__ == "__main__":
    main()
