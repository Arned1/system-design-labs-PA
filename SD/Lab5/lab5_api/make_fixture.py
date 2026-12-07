"""Date sintetice (NU sunt cotații reale) pentru demonstrația cache-ului. Sursa durabilă = SQLite."""
import sqlite3, os
if os.path.exists("market.db"): os.remove("market.db")
db = sqlite3.connect("market.db")
db.executescript("""
CREATE TABLE stock (ticker TEXT PRIMARY KEY, name TEXT, sector TEXT, index_group TEXT, currency TEXT);
CREATE TABLE latest_price (ticker TEXT PRIMARY KEY, price REAL, previous_close REAL, provider_time TEXT);
""")
rows = [
 ("SHEL","Shell plc","Energy","FTSE_100","GBX",2745.5,2731.0,"2026-11-30T09:30:00Z"),
 ("AZN","AstraZeneca plc","Health Care","FTSE_100","GBX",11020.0,10890.0,"2026-11-30T09:30:00Z"),
 ("HSBA","HSBC Holdings plc","Financials","FTSE_100","GBX",812.4,805.2,"2026-11-30T09:30:00Z"),
 ("ULVR","Unilever plc","Consumer Staples","FTSE_100","GBX",4310.0,4352.0,"2026-11-30T09:30:00Z"),
 ("BP.","BP p.l.c.","Energy","FTSE_100","GBX",455.3,461.9,"2026-11-30T09:30:00Z"),
 ("RIO","Rio Tinto plc","Materials","FTSE_100","GBX",4980.0,4925.0,"2026-11-30T09:30:00Z"),
 ("VOD","Vodafone Group Plc","Communication Services","FTSE_100","GBX",71.2,72.6,"2026-11-30T09:30:00Z"),
 ("LLOY","Lloyds Banking Group plc","Financials","FTSE_100","GBX",58.9,58.1,"2026-11-30T09:30:00Z"),
 ("GSK","GSK plc","Health Care","FTSE_100","GBX",1604.0,1618.0,"2026-11-30T09:30:00Z"),
 ("BARC","Barclays PLC","Financials","FTSE_100","GBX",287.6,283.0,"2026-11-30T09:30:00Z"),
 ("TSCO","Tesco PLC","Consumer Staples","FTSE_100","GBX",371.5,370.2,"2026-11-30T09:30:00Z"),
 ("NG.","National Grid plc","Utilities","FTSE_100","GBX",1075.0,1081.0,"2026-11-30T09:30:00Z"),
]
db.executemany("INSERT INTO stock VALUES (?,?,?,?,?)", [r[:5] for r in rows])
db.executemany("INSERT INTO latest_price VALUES (?,?,?,?)", [(r[0],r[5],r[6],r[7]) for r in rows])
db.commit()
print("fixture ok:", db.execute("select count(*) from latest_price").fetchone()[0], "rows")
