import sqlite3
import sys

sys.path.insert(0, "project")

from ledger import report_export as ex

conn = sqlite3.connect(":memory:")
conn.execute("CREATE TABLE records (record_id, ledger_id, category_id)")
conn.execute("INSERT INTO records VALUES ('R-1','LG-1','CAT-1')")

rows = ex.export_by_category(conn, "LG-1", "CAT-1")
print(rows)
print(len(rows))
