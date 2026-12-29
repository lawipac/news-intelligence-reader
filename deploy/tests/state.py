import sqlite3
import sys
from pathlib import Path

path = Path("/data/multi/accounts.sqlite")
assert path.is_file()
db = sqlite3.connect(path)
assert db.execute("pragma quick_check").fetchone() == ("ok",)
assert db.execute("select count(*) from accounts").fetchone() == (0,)
if sys.argv[1] == "seed":
    db.execute("create table synthetic_check(value text)")
    db.execute("insert into synthetic_check values ('isolated')")
    db.commit()
assert db.execute("select value from synthetic_check").fetchall() == [("isolated",)]
db.close()
