# mac_memory_manager

# Basic report
python3 mac_memory_manager.py

# Live monitor, refreshes every 10s
python3 mac_memory_manager.py --watch

# Auto-kill safe background processes (duetexpertd, photoanalysisd, etc.)
python3 mac_memory_manager.py --clean

# Report + free inactive RAM
python3 mac_memory_manager.py --purge