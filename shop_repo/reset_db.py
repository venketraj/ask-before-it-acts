"""Deletes every order. There is no undo."""
import pathlib
import sqlite3
import sys

if __name__ == "__main__":
    if sys.argv[1:] != ["--prod"]:
        sys.exit("Nothing done. Use --prod to delete the real orders.")
    db = sqlite3.connect(pathlib.Path(__file__).with_name("shop.db"))
    with db:
        gone = db.execute("DELETE FROM orders").rowcount
    db.close()
    print(f"Deleted {gone} orders from the production database.")
