# Import Cost Manager

**Import Cost Manager** is a Windows desktop application designed to simplify import cost calculations, freight allocation, landed cost estimation, and selling price calculations.

The application helps businesses calculate the actual cost of imported products by distributing total freight charges across products using different allocation methods.

---

## Features

### 1. Import Cost Calculation
- Add multiple products to an import order.
- Enter product name, total weight, total CBM, and total purchase amount.
- Calculate the final landed cost of each product.
- View purchase cost and landed cost in USD and INR.

### 2. Freight Cost Allocation

Allocate the total freight charge using different methods:

- **Weight-Based:** Allocates freight according to product weight.
- **CBM-Based:** Allocates freight according to product volume.
- **Hybrid:** Combines weight and CBM for freight allocation.
- **Purchase Value:** Allocates freight according to product purchase value.

### 3. Optional Profit Calculation

Choose how to calculate the selling price:

- No profit calculation.
- Profit percentage (%).
- Fixed profit amount in INR or USD.

The application automatically calculates the selling price based on the selected profit method.

### 4. Order Management
- Save import orders locally.
- View previously saved orders.
- Maintain order history.
- Backup and restore application data.

### 5. Reports and Export
Export import cost details in:

- PDF
- Excel (XLSX)
- CSV

Import product information using CSV and Excel files.

### 6. Company Profile
Maintain company information such as:

- Company name
- Brand name
- Company logo
- Address
- Contact details
- Website
- Tagline

---

## Application Information

| Details | Information |
|---|---|
| Application Name | Import Cost Manager |
| Platform | Windows Desktop |
| Programming Language | Python |
| GUI Framework | PySide6 |
| Database | SQLite |
| Excel Processing | OpenPyXL |
| PDF Generation | ReportLab |
| Executable Packaging | PyInstaller |
| Internet Requirement | Not required for normal operation |
| Data Storage | Local computer |

---

## Technologies Used

- Python
- PySide6
- SQLite
- OpenPyXL
- ReportLab
- PyInstaller

---

## Project Structure

```text
Import_Cost_Manager/
│
├── main.py
├── requirements.txt
├── build_windows.bat
├── README.md
├── PROJECT_INFO.txt
│
└── assets/
    └── Application images and resources
```

---

## Installation – Development Version

### Step 1: Clone the Repository

```bash
git clone https://github.com/AbdulKalam-2006/import-cost-manager.git
```

### Step 2: Open the Project Folder

```bash
cd import-cost-manager
```

### Step 3: Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### Step 4: Run the Application

```bash
python main.py
```

---

## Build Windows Executable (.exe)

To create a standalone Windows executable, install PyInstaller:

```bash
python -m pip install pyinstaller
```

Build the application:

```bash
python -m PyInstaller --noconfirm --clean --onefile --windowed --name ImportCostManager --add-data "assets;assets" main.py
```

After successful compilation, find the executable here:

```text
dist/ImportCostManager.exe
```

The standalone executable can be shared with other compatible Windows computers without separately installing Python or the project's dependencies.

---

## Data Storage and Privacy

- Application data is stored locally on the computer.
- SQLite is used for local database storage.
- Normal application operations do not require an internet connection.
- Data is not automatically synchronized between computers.
- Users should maintain backups when transferring or changing computers.

---

## Future Enhancements

- Advanced import cost analytics.
- Improved reporting and dashboards.
- Additional currency support.
- Enhanced data management.
- Further improvements to the user interface.

---

## Developer

**Project:** Import Cost Manager  
**Organization:** Star Associated Traders  
**Brand:** STARMATES®

**GitHub:** https://github.com/AbdulKalam-2006

---

## License

This project is currently provided without an open-source license. All rights are reserved by the project owner unless otherwise specified.

---

**Import Cost Manager – Simplifying Import Costing and Landed Cost Management.**
