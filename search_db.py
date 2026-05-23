import sqlite3

def search_db(query):
    conn = sqlite3.connect('db.sqlite3')
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    
    for table in tables:
        table_name = table[0]
        try:
            cursor.execute(f"SELECT * FROM {table_name}")
            rows = cursor.fetchall()
            for row in rows:
                if any(query.lower() in str(cell).lower() for cell in row):
                    print(f"Table {table_name}: {row}")
        except Exception as e:
            print(f"Error searching table {table_name}: {e}")
    
    conn.close()

if __name__ == "__main__":
    print("Searching for 'Wili'...")
    search_db('Wili')
    print("\nSearching for 'Quran'...")
    search_db('Quran')
