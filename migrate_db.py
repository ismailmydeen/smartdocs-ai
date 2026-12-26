import sqlite3

conn = sqlite3.connect("smartdocs_history.db")
cursor = conn.cursor()

cursor.execute("PRAGMA table_info(conversation_history)")
columns = [row[1] for row in cursor.fetchall()]

if "session_id" not in columns:
    cursor.execute("""
        ALTER TABLE conversation_history
        ADD COLUMN session_id VARCHAR(100) NOT NULL DEFAULT 'default'
    """)
    conn.commit()
    print("Migration successful! session_id column added.")
else:
    print("session_id column already exists.")

conn.close()