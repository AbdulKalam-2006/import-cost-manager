# Import Cost Manager – Premium Edition v4

Offline Windows desktop application for Star Associated Traders.

## What's improved in v4
- Fixed the `QPixmap` import (it is imported from `PySide6.QtGui`).
- Larger, more readable fonts and input fields.
- Stronger, high-contrast wizard navigation with a clearly visible **Continue** button.
- New illustrated global-trade theme banner used in the application.
- Added a **Company Profile** page in the sidebar.
- Company profile supports company name, brand name, tagline, logo, address, phone, email, website and optional GSTIN.
- Company profile and uploaded logo are saved locally on this computer.
- Existing import-cost calculations, SQLite order database, and export workflows are retained.

## Requirements
- Windows 10/11
- Python 3.10 or later

## Run from source
1. Extract this ZIP.
2. Open the `Import_Cost_Manager_Premium_v4` folder.
3. Open PowerShell in that folder.
4. Run:

```powershell
python -m pip install -r requirements.txt
python main.py
```

## Build the Windows application
Double-click `build_windows.bat`. When the build finishes, run:

`dist\ImportCostManager\ImportCostManager.exe`

Keep the complete `dist\ImportCostManager` folder together when moving the application to another computer.

## Local data
Import orders continue to use the existing local database location:

`%LOCALAPPDATA%\StarAssociatedTraders\ImportCostManager\import_cost_manager_v3.db`

Company profile settings and the selected logo are stored under:

`%LOCALAPPDATA%\StarAssociatedTraders\ImportCostManager\`

No online account or cloud service is required.

## Important
This ZIP has passed Python syntax compilation. The graphical interface has not been runtime-tested on your Windows computer in this session. Please test `python main.py` before building the EXE.
