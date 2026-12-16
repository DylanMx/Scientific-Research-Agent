
CREATE TABLE IF NOT EXISTS principals(name TEXT PRIMARY KEY,hash TEXT UNIQUE,expires REAL,revoked INTEGER);
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES principals(name),key TEXT,body TEXT,hash TEXT,
 state TEXT,generation INTEGER, created REAL,updated REAL,config TEXT,outcome TEXT,code TEXT,
 op TEXT,draft TEXT,expires REAL,UNIQUE(owner,key));
CREATE INDEX IF NOT EXISTS recent ON jobs(owner,created DESC,id DESC);
CREATE INDEX IF NOT EXISTS queue ON jobs(state,created);
CREATE TABLE IF NOT EXISTS bindings(id TEXT PRIMARY KEY REFERENCES jobs,run TEXT UNIQUE,thread TEXT UNIQUE,seal TEXT);
CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY REFERENCES jobs,owner TEXT,op TEXT,draft TEXT,decision TEXT,at REAL);
CREATE TABLE IF NOT EXISTS projections(id TEXT PRIMARY KEY REFERENCES jobs,op TEXT UNIQUE,proof TEXT);
CREATE TABLE IF NOT EXISTS events(id TEXT REFERENCES jobs,seq INTEGER,kind TEXT,detail TEXT,at REAL,source TEXT,PRIMARY KEY(id,seq),UNIQUE(id,source));
CREATE UNIQUE INDEX IF NOT EXISTS terminal ON events(id) WHERE kind='terminal';
PRAGMA user_version=3;
