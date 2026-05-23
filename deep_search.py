import os

def search_files(query):
    for root, dirs, files in os.walk('.'):
        if '.venv' in dirs:
            dirs.remove('.venv')
        if '.git' in dirs:
            dirs.remove('.git')
        for file in files:
            file_path = os.path.join(root, file)
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    if query.lower() in content.lower():
                        print(f"Found in {file_path}")
            except Exception as e:
                pass

if __name__ == "__main__":
    print("Searching for 'Wili'...")
    search_files('Wili')
    print("\nSearching for 'Quran'...")
    search_files('Quran')
