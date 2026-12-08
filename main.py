import sys, os, sqlite3, csv, shutil, json
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QMessageBox,
    QComboBox, QDateEdit, QFileDialog, QHeaderView, QStackedWidget, QFrame,
    QDoubleSpinBox, QSpinBox, QAbstractItemView, QRadioButton, QButtonGroup,
    QGroupBox, QProgressBar, QTextEdit
)

APP = "Import Cost Manager"
COMPANY = "Star Associated Traders"
ALLOCATIONS = ["Weight-based", "CBM-based", "Hybrid", "Purchase-value"]
PRODUCT_HEADERS = ["Product Name", "Product Code", "Quantity", "Total Weight (kg)", "Total Purchase Amount (USD)", "Total CBM"]
EXPENSE_HEADERS = ["Expense Name", "Amount (INR)"]

def data_dir():
    p = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "StarAssociatedTraders" / "ImportCostManager"
    p.mkdir(parents=True, exist_ok=True)
    return p

DB_PATH = data_dir() / "import_cost_manager_v3.db"

def resource_path(relative):
    base = getattr(sys, "_MEIPASS", str(Path(__file__).resolve().parent))
    return str(Path(base) / relative)

def num(value):
    try:
        return float(str(value).replace(",", "").strip() or 0)
    except Exception:
        return 0.0

def inr(value):
    return "₹{:,.2f}".format(value)

class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, reference TEXT, supplier TEXT, country TEXT,
            order_date TEXT, currency TEXT, exchange_rate REAL,
            allocation TEXT, weight_pct REAL, cbm_pct REAL,
            total_weight REAL, total_cbm REAL, total_purchase REAL,
            landed_total REAL, freight_charge REAL DEFAULT 0, profit_mode TEXT DEFAULT 'None',
            profit_value REAL DEFAULT 0, profit_currency TEXT DEFAULT 'USD',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,
            name TEXT, code TEXT, quantity INTEGER, weight REAL,
            purchase REAL, cbm REAL, allocated_expense REAL, landed REAL, unit_cost REAL
        );
        CREATE TABLE IF NOT EXISTS expenses(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,
            name TEXT, amount REAL
        );
        """)
        self.conn.commit()

    def save_order(self, basic, products, freight, allocation, wp, cp, profit_mode, profit_value, profit_currency):
        cur = self.conn.cursor()
        cur.execute("""INSERT INTO orders
            (name,reference,supplier,country,order_date,currency,exchange_rate,allocation,weight_pct,cbm_pct,
             total_weight,total_cbm,total_purchase,landed_total,freight_charge,profit_mode,profit_value,profit_currency)
             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (basic["name"], basic["reference"], basic["supplier"], basic["country"], basic["date"],
             "USD", basic["rate"], allocation, wp, cp,
             sum(p["weight"] for p in products), sum(p["cbm"] for p in products),
             sum(p["purchase"] for p in products), 0, freight, profit_mode, profit_value, profit_currency))
        oid = cur.lastrowid
        if freight:
            cur.execute("INSERT INTO expenses(order_id,name,amount) VALUES(?,?,?)", (oid, "Total Freight Charge", freight))
        weights = sum(p["weight"] for p in products)
        cbms = sum(p["cbm"] for p in products)
        purchase_sum = sum(p["purchase"] for p in products)
        allocations = []
        for p in products:
            if allocation == "Weight-based":
                share = p["weight"] / weights if weights else 0
            elif allocation == "CBM-based":
                share = p["cbm"] / cbms if cbms else 0
            elif allocation == "Purchase-value":
                share = p["purchase"] / purchase_sum if purchase_sum else 0
            else:
                share = (wp/100)*(p["weight"]/weights if weights else 0) + (cp/100)*(p["cbm"]/cbms if cbms else 0)
            allocations.append(freight * share)
        if allocations and freight:
            allocations[-1] += freight - sum(allocations)
        landed_sum = 0
        for p, alloc in zip(products, allocations):
            purchase_inr = p["purchase"] * basic["rate"]
            landed = purchase_inr + alloc
            landed_sum += landed
            cur.execute("""INSERT INTO products
                (order_id,name,code,quantity,weight,purchase,cbm,allocated_expense,landed,unit_cost)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (oid,p["name"],p["code"],p["quantity"],p["weight"],p["purchase"],p["cbm"],alloc,landed,
                 landed/p["quantity"] if p["quantity"] else 0))
        cur.execute("UPDATE orders SET landed_total=? WHERE id=?", (landed_sum,oid))
        self.conn.commit()
        return oid

    def orders(self):
        return self.conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()

    def order(self, oid):
        return self.conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()

    def products(self, oid):
        return self.conn.execute("SELECT * FROM products WHERE order_id=? ORDER BY id", (oid,)).fetchall()

    def expenses(self, oid):
        return self.conn.execute("SELECT * FROM expenses WHERE order_id=? ORDER BY id", (oid,)).fetchall()

    def delete(self, oid):
        self.conn.execute("DELETE FROM orders WHERE id=?", (oid,))
        self.conn.commit()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.setWindowTitle(f"{APP} | {COMPANY}")
        self.resize(1440, 900)
        self.products_data = []
        self.expenses_data = []
        self.selected_allocation = "Weight-based"
        self.hybrid_weight = 50
        self.hybrid_cbm = 50
        self.order_id = None
        self.setStyleSheet("""
            QWidget { font-family: 'Segoe UI'; font-size: 12pt; color:#243044; }
            QLabel { font-size: 12pt; }
            QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox { font-size: 13pt; min-height:30px; }
            QFormLayout QLabel { font-size: 12pt; font-weight:600; }
            QPushButton { font-size: 12pt; min-height:28px; }
            QMainWindow { background:#f4f8f2; }
            QFrame#sidebar { background:#173f35; }
            QLabel#brand { color:white; font-size:17pt; font-weight:800; padding:10px 8px; }
            QPushButton#nav { background:transparent; color:#e4f4e9; text-align:left; padding:14px 16px; border:0; border-radius:12px; }
            QPushButton#nav:hover, QPushButton#nav[selected="true"] { background:#2b6955; color:white; }
            QLabel#pageTitle { font-size:26pt; font-weight:800; color:#173f35; }
            QLabel#muted { color:#708078; }
            QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox { background:white; border:2px solid #e1eadf; border-radius:11px; padding:10px; min-height:22px; }
            QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QDoubleSpinBox:focus { border:2px solid #58a66c; }
            QPushButton { background:#287B59; color:white; border:0; border-radius:13px; padding:13px 22px; font-weight:800; }
            QPushButton#nextAction { background:#176B4B; color:white; font-size:14pt; min-width:155px; min-height:48px; border:2px solid #F0C75E; }
            QPushButton#nextAction:hover { background:#0F573D; }
            QPushButton#backAction { min-width:130px; min-height:48px; font-size:12pt; }
            QPushButton:hover { background:#438d58; }
            QPushButton[secondary="true"] { background:#e5f1e4; color:#24533b; }
            QPushButton[danger="true"] { background:#d85b50; }
            QTableWidget { background:white; border:2px solid #e1eadf; border-radius:13px; gridline-color:#eff4ed; selection-background-color:#ddf1d9; selection-color:#173f35; }
            QHeaderView::section { background:#e7f3e4; color:#24533b; padding:11px; border:0; font-weight:800; }
            QGroupBox { background:white; border:2px solid #e1eadf; border-radius:15px; margin-top:12px; padding:15px; font-weight:800; }
            QGroupBox::title { subcontrol-origin:margin; left:14px; padding:0 6px; color:#24533b; }
            QRadioButton { spacing:9px; padding:10px; }
            QProgressBar { background:#e3eee0; border:0; border-radius:4px; }
            QProgressBar::chunk { background:#65b66f; border-radius:4px; }
        """)
        root = QWidget()
        outer = QHBoxLayout(root); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        self.sidebar = QFrame(); self.sidebar.setObjectName("sidebar"); self.sidebar.setFixedWidth(235)
        side = QVBoxLayout(self.sidebar); side.setContentsMargins(14,18,14,18); side.setSpacing(8)
        brand = QLabel("IMPORT COST\nMANAGER"); brand.setObjectName("brand"); side.addWidget(brand)
        self.company_sidebar = QLabel("STAR ASSOCIATED TRADERS"); self.company_sidebar.setStyleSheet("color:#c3d8cf;font-size:9pt;padding:0 8px 20px;")
        side.addWidget(self.company_sidebar)
        self.nav_new = self.nav_button("＋   New order", lambda: self.start_new())
        self.nav_view = self.nav_button("▤   View existing order", lambda: self.show_existing())
        self.nav_delete = self.nav_button("⌫   Delete order", lambda: self.show_delete_orders())
        self.nav_backup = self.nav_button("⇧   Backup / Restore", lambda: self.backup_restore())
        self.nav_profile = self.nav_button("◈   Company Profile", lambda: self.show_company_profile())
        for b in [self.nav_new,self.nav_view,self.nav_profile,self.nav_delete,self.nav_backup]: side.addWidget(b)
        side.addStretch()
        foot = QLabel("Offline desktop application\nYour data stays on this computer")
        foot.setStyleSheet("color:#9fb6d2;padding:8px;font-size:8pt;")
        side.addWidget(foot)
        outer.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack,1)
        self.setCentralWidget(root)
        self.build_wizard()
        self.build_existing()
        self.build_company_profile()
        self.stack.setCurrentIndex(0)
        self.set_nav(self.nav_new)

    def nav_button(self, text, callback):
        b=QPushButton(text); b.setObjectName("nav"); b.clicked.connect(callback); return b

    def set_nav(self, active):
        for b in [self.nav_new,self.nav_view,self.nav_profile,self.nav_delete,self.nav_backup]:
            b.setProperty("selected", b is active)
            b.style().unpolish(b); b.style().polish(b)

    def page(self, title, subtitle=""):
        w=QWidget(); l=QVBoxLayout(w); l.setContentsMargins(34,28,34,28); l.setSpacing(16)
        t=QLabel(title); t.setObjectName("pageTitle"); l.addWidget(t)
        if subtitle:
            s=QLabel(subtitle); s.setObjectName("muted"); l.addWidget(s)
        return w,l

    def build_wizard(self):
        self.wizard=QWidget(); root=QVBoxLayout(self.wizard); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        top=QFrame(); top.setStyleSheet("background:white;border-bottom:1px solid #e2e8f0;")
        tl=QVBoxLayout(top); tl.setContentsMargins(32,14,32,14)
        self.step_label=QLabel("STEP 1 OF 4  •  BASIC DETAILS"); self.step_label.setStyleSheet("color:#3478c7;font-weight:700;")
        tl.addWidget(self.step_label)
        self.progress=QProgressBar(); self.progress.setRange(0,4); self.progress.setValue(1); self.progress.setTextVisible(False); self.progress.setFixedHeight(5)
        self.progress.setStyleSheet("QProgressBar{background:#e3eee0;border:0;border-radius:3px;} QProgressBar::chunk{background:#65b66f;border-radius:3px;}")
        tl.addWidget(self.progress)
        root.addWidget(top)
        self.steps=QStackedWidget(); root.addWidget(self.steps,1)
        self.build_step_basic(); self.build_step_products(); self.build_step_allocation(); self.build_step_review()
        bottom=QFrame(); bottom.setStyleSheet("background:white;border-top:1px solid #e2e8f0;")
        bl=QHBoxLayout(bottom); bl.setContentsMargins(32,12,32,12); bottom.setMinimumHeight(76)
        self.back_btn=QPushButton("←  Back"); self.back_btn.setObjectName("backAction"); self.back_btn.setProperty("secondary",True); self.back_btn.clicked.connect(self.go_back)
        self.save_btn=QPushButton("Save order"); self.save_btn.setProperty("secondary",True); self.save_btn.clicked.connect(self.save_order); self.save_btn.hide()
        self.next_btn = QPushButton("Continue  →")
        self.next_btn.setObjectName("nextAction")
        self.next_btn.setMinimumSize(200, 60)
        self.next_btn.setCursor(Qt.PointingHandCursor)
        # Direct styling ensures the button remains visible even if the global theme changes.
        self.next_btn.setStyleSheet("""
            QPushButton#nextAction {
                background-color: #176B4B;
                color: #FFFFFF;
                border: 2px solid #E6B94F;
                border-radius: 14px;
                padding: 12px 28px;
                font-family: 'Segoe UI';
                font-size: 16pt;
                font-weight: 800;
            }
            QPushButton#nextAction:hover {
                background-color: #0F573D;
                color: #FFFFFF;
                border: 2px solid #F5D477;
            }
            QPushButton#nextAction:pressed {
                background-color: #0A4430;
                color: #FFFFFF;
            }
            QPushButton#nextAction:disabled {
                background-color: #AAB8B0;
                color: #FFFFFF;
                border: 2px solid #AAB8B0;
            }
        """)
        self.next_btn.clicked.connect(self.go_next)
        bl.addWidget(self.back_btn); bl.addStretch(); bl.addWidget(self.save_btn); bl.addWidget(self.next_btn)
        root.addWidget(bottom)
        self.stack.addWidget(self.wizard)

    def build_company_profile(self):
        w,l=self.page("Company profile","Set up your business identity. These details are saved locally and can be used in reports.")
        banner=QLabel()
        banner.setFixedHeight(145)
        banner.setAlignment(Qt.AlignCenter)
        banner.setPixmap(QPixmap(resource_path("assets/import_theme_banner.png")).scaled(1100,145,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation))
        banner.setStyleSheet("border-radius:16px;border:1px solid #d5e5da;")
        l.addWidget(banner)
        card=QGroupBox("🏢  Business identity")
        form=QFormLayout(card); form.setSpacing(12)
        self.cp_company=QLineEdit(); self.cp_company.setPlaceholderText("Company / legal name")
        self.cp_brand=QLineEdit(); self.cp_brand.setPlaceholderText("Brand name")
        self.cp_tagline=QLineEdit(); self.cp_tagline.setPlaceholderText("Short business tagline")
        self.cp_address=QTextEdit(); self.cp_address.setPlaceholderText("Business address"); self.cp_address.setFixedHeight(78)
        self.cp_phone=QLineEdit(); self.cp_phone.setPlaceholderText("Phone number")
        self.cp_email=QLineEdit(); self.cp_email.setPlaceholderText("Business email")
        self.cp_website=QLineEdit(); self.cp_website.setPlaceholderText("Website")
        self.cp_gstin=QLineEdit(); self.cp_gstin.setPlaceholderText("Optional — company GSTIN")
        self.cp_logo_path=""
        logo_row=QHBoxLayout()
        self.cp_logo_preview=QLabel("Company logo")
        self.cp_logo_preview.setAlignment(Qt.AlignCenter)
        self.cp_logo_preview.setFixedSize(150,100)
        self.cp_logo_preview.setStyleSheet("background:#f3f7f2;border:1px dashed #9bb8a4;border-radius:12px;color:#678174;")
        choose_logo=QPushButton("Choose logo image")
        choose_logo.setProperty("secondary",True); choose_logo.clicked.connect(self.choose_company_logo)
        logo_row.addWidget(self.cp_logo_preview); logo_row.addWidget(choose_logo); logo_row.addStretch()
        form.addRow("Company name",self.cp_company)
        form.addRow("Brand name",self.cp_brand)
        form.addRow("Tagline",self.cp_tagline)
        form.addRow("Logo",logo_row)
        form.addRow("Business address",self.cp_address)
        form.addRow("Phone",self.cp_phone)
        form.addRow("Email",self.cp_email)
        form.addRow("Website",self.cp_website)
        form.addRow("GSTIN (optional)",self.cp_gstin)
        l.addWidget(card)
        actions=QHBoxLayout()
        save=QPushButton("Save company profile  ✓"); save.clicked.connect(self.save_company_profile)
        reset=QPushButton("Load saved profile"); reset.setProperty("secondary",True); reset.clicked.connect(self.load_company_profile)
        actions.addWidget(save); actions.addWidget(reset); actions.addStretch()
        l.addLayout(actions)
        l.addStretch()
        self.stack.addWidget(w)
        self.load_company_profile()

    def choose_company_logo(self):
        path,_=QFileDialog.getOpenFileName(self,"Choose company logo","","Images (*.png *.jpg *.jpeg *.webp)")
        if not path:return
        target=data_dir()/("company_logo"+Path(path).suffix.lower())
        shutil.copy2(path,target)
        self.cp_logo_path=str(target)
        pix=QPixmap(self.cp_logo_path)
        if not pix.isNull():
            self.cp_logo_preview.setPixmap(pix.scaled(140,90,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            self.cp_logo_preview.setText("")

    def save_company_profile(self):
        data={"company":self.cp_company.text().strip(),"brand":self.cp_brand.text().strip(),
              "tagline":self.cp_tagline.text().strip(),"address":self.cp_address.toPlainText().strip(),
              "phone":self.cp_phone.text().strip(),"email":self.cp_email.text().strip(),
              "website":self.cp_website.text().strip(),"gstin":self.cp_gstin.text().strip(),
              "logo":self.cp_logo_path}
        with open(data_dir()/"company_profile.json","w",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,indent=2)
        self.company_sidebar.setText(data["brand"] or data["company"] or "STAR ASSOCIATED TRADERS")
        QMessageBox.information(self,"Profile saved","Company profile saved on this computer.")

    def load_company_profile(self):
        path=data_dir()/"company_profile.json"
        if not path.exists():return
        try:
            data=json.loads(path.read_text(encoding="utf-8"))
            self.cp_company.setText(data.get("company",""))
            self.company_sidebar.setText(data.get("brand") or data.get("company") or "STAR ASSOCIATED TRADERS")
            self.cp_brand.setText(data.get("brand",""))
            self.cp_tagline.setText(data.get("tagline",""))
            self.cp_address.setPlainText(data.get("address",""))
            self.cp_phone.setText(data.get("phone",""))
            self.cp_email.setText(data.get("email",""))
            self.cp_website.setText(data.get("website",""))
            self.cp_gstin.setText(data.get("gstin",""))
            self.cp_logo_path=data.get("logo","")
            if self.cp_logo_path and Path(self.cp_logo_path).exists():
                pix=QPixmap(self.cp_logo_path)
                self.cp_logo_preview.setPixmap(pix.scaled(140,90,Qt.KeepAspectRatio,Qt.SmoothTransformation))
                self.cp_logo_preview.setText("")
        except Exception as e:
            QMessageBox.warning(self,"Profile could not be loaded",str(e))

    def show_company_profile(self):
        self.stack.setCurrentIndex(2)
        self.set_nav(self.nav_profile)

    def build_step_basic(self):
        w,l=self.page("Basic details","Enter the import order information. No sample values are pre-filled.")
        hero=QLabel(); hero.setAlignment(Qt.AlignCenter); hero.setFixedHeight(190)
        hero.setPixmap(QPixmap(resource_path("assets/import_theme_banner.png")).scaled(1200,190,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation))
        hero.setStyleSheet("background:#e6f3e4;border:1px solid #d7e7dc;border-radius:18px;padding:4px;")
        l.addWidget(hero)
        formbox=QGroupBox("📦  Order information"); form=QFormLayout(formbox); form.setSpacing(14)
        self.f_name=QLineEdit(); self.f_name.setPlaceholderText("Enter order name")
        self.f_ref=QLineEdit(); self.f_ref.setPlaceholderText("Enter order / invoice reference")
        self.f_supplier=QLineEdit(); self.f_supplier.setPlaceholderText("Enter supplier name")
        self.f_country=QLineEdit(); self.f_country.setPlaceholderText("Enter country of origin")
        self.f_date=QDateEdit(); self.f_date.setCalendarPopup(True); self.f_date.setDisplayFormat("dd MMM yyyy"); self.f_date.setDate(date.today())
        self.f_rate=QLineEdit(); self.f_rate.setPlaceholderText("Example: 85.50")
        for label,widget in [("Order name *",self.f_name),("Order reference",self.f_ref),("Supplier name",self.f_supplier),
            ("Country of origin",self.f_country),("Order date",self.f_date),("USD to INR exchange rate *",self.f_rate)]:
            form.addRow(label,widget)
        form.setLabelAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        l.addWidget(formbox); l.addStretch()
        self.steps.addWidget(w)

    def build_step_products(self):
        w,l=self.page("Products","Enter one product per row. All product values are total values for that product line.")
        bar=QHBoxLayout()
        self.template_btn=QPushButton("Download Excel sample"); self.template_btn.setProperty("secondary",True); self.template_btn.clicked.connect(self.download_template)
        self.import_btn=QPushButton("Upload Excel / CSV"); self.import_btn.clicked.connect(self.import_products)
        self.addrow_btn=QPushButton("+ Add product row"); self.addrow_btn.setProperty("secondary",True); self.addrow_btn.clicked.connect(lambda:self.add_product_row())
        bar.addWidget(self.template_btn); bar.addWidget(self.import_btn); bar.addStretch(); bar.addWidget(self.addrow_btn)
        l.addLayout(bar)
        note=QLabel("Excel columns: Product Name, Product Code, Quantity, Total Weight (kg), Total Purchase Amount (USD), Total CBM. Leave unused cells blank.")
        note.setObjectName("muted"); l.addWidget(note)
        self.product_table=QTableWidget(0,len(PRODUCT_HEADERS)); self.product_table.setHorizontalHeaderLabels(PRODUCT_HEADERS)
        self.product_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.product_table.verticalHeader().setDefaultSectionSize(42)
        self.product_table.setAlternatingRowColors(True)
        self.product_table.setStyleSheet("alternate-background-color:#f8fafd;")
        self.product_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        l.addWidget(self.product_table,1)
        actions=QHBoxLayout()
        remove=QPushButton("Remove selected row"); remove.setProperty("danger",True); remove.clicked.connect(self.remove_product_row)
        actions.addWidget(remove); actions.addStretch()
        self.product_totals=QLabel("Products: 0   |   Weight: 0 kg   |   Purchase: 0   |   CBM: 0")
        self.product_totals.setStyleSheet("font-weight:700;color:#24476d;")
        actions.addWidget(self.product_totals); l.addLayout(actions)
        self.product_table.itemChanged.connect(self.update_product_totals)
        self.steps.addWidget(w)

    def build_step_allocation(self):
        w,l=self.page("Freight & allocation","Choose one method to distribute the combined total freight charge across all products.")
        group=QGroupBox("Select allocation method")
        gl=QVBoxLayout(group)
        self.alloc_group=QButtonGroup(self)
        descriptions=[
            ("Weight-based allocation","Distribute expenses according to each product's share of total shipment weight."),
            ("CBM-based allocation","Distribute expenses according to the container space occupied by each product."),
            ("Hybrid allocation (recommended)","Combine weight and CBM percentages. The two percentages must total 100%."),
            ("Purchase-value allocation","Distribute expenses according to each product's share of purchase value.")
        ]
        self.alloc_radios=[]
        for i,(name,desc) in enumerate(descriptions):
            rb=QRadioButton(name+"   —   "+desc); rb.setObjectName("allocOption")
            self.alloc_group.addButton(rb,i); gl.addWidget(rb); self.alloc_radios.append(rb)
        self.alloc_radios[0].setChecked(True)
        self.alloc_group.buttonClicked.connect(self.allocation_changed)
        l.addWidget(group)
        self.hybrid_box=QGroupBox("Hybrid percentage")
        hb=QFormLayout(self.hybrid_box)
        self.wp=QSpinBox(); self.wp.setRange(0,100); self.wp.setValue(50); self.wp.setSuffix(" %")
        self.cp=QSpinBox(); self.cp.setRange(0,100); self.cp.setValue(50); self.cp.setSuffix(" %")
        self.wp.valueChanged.connect(self.sync_hybrid); self.cp.valueChanged.connect(self.sync_hybrid)
        hb.addRow("Weight contribution",self.wp); hb.addRow("CBM contribution",self.cp)
        self.hybrid_total=QLabel("Total: 100%"); self.hybrid_total.setStyleSheet("font-weight:700;color:#22804a;")
        hb.addRow("",self.hybrid_total)
        l.addWidget(self.hybrid_box); self.hybrid_box.hide()
        exp=QGroupBox("🚚  Total freight charge")
        el=QVBoxLayout(exp)
        hint=QLabel("Enter the combined freight and import-related transport charge in INR. No separate charge categories.")
        hint.setObjectName("muted"); el.addWidget(hint)
        self.freight_input=QDoubleSpinBox(); self.freight_input.setRange(0,999999999999); self.freight_input.setDecimals(2); self.freight_input.setPrefix("₹ "); self.freight_input.setSingleStep(500)
        self.freight_input.valueChanged.connect(self.update_freight_total); el.addWidget(self.freight_input)
        self.exp_total=QLabel("Total freight charge: ₹0.00"); self.exp_total.setStyleSheet("font-weight:800;color:#24533b;font-size:12pt;")
        el.addWidget(self.exp_total); l.addWidget(exp)
        profit=QGroupBox("✨  Optional profit & selling price")
        pf=QFormLayout(profit)
        self.profit_mode=QComboBox(); self.profit_mode.addItems(["No profit", "Percentage (%)", "Fixed amount"])
        self.profit_value=QDoubleSpinBox(); self.profit_value.setRange(0,999999999); self.profit_value.setDecimals(2); self.profit_value.setValue(0)
        self.profit_value_label=QLabel("Profit value")
        self.profit_currency=QComboBox(); self.profit_currency.addItems(["USD", "INR"])
        self.profit_mode.currentTextChanged.connect(self.update_profit_controls)
        pf.addRow("Profit calculation",self.profit_mode); pf.addRow(self.profit_value_label,self.profit_value); pf.addRow("Fixed profit currency",self.profit_currency)
        note=QLabel("Optional: leave as No profit to show landed cost only. Fixed profit is applied per product unit; percentage is calculated on unit landed cost.")
        note.setObjectName("muted"); pf.addRow("",note); l.addWidget(profit)
        self.steps.addWidget(w)
        self.update_profit_controls()

    def build_step_review(self):
        w,l=self.page("Review & save","Check the order totals and product landed cost before saving.")
        self.review_summary=QTextEdit(); self.review_summary.setReadOnly(True)
        self.review_summary.setStyleSheet("background:white;border:1px solid #dce3ed;border-radius:8px;padding:16px;font-size:11pt;")
        l.addWidget(self.review_summary,1)
        self.steps.addWidget(w)

    def add_product_row(self, values=None):
        r=self.product_table.rowCount(); self.product_table.insertRow(r)
        vals=values or ["","","","","",""]
        for c,v in enumerate(vals):
            item=QTableWidgetItem(str(v) if v is not None else "")
            if c>=2: item.setTextAlignment(Qt.AlignRight|Qt.AlignVCenter)
            self.product_table.setItem(r,c,item)
        self.update_product_totals()

    def remove_product_row(self):
        rows=sorted({i.row() for i in self.product_table.selectedIndexes()},reverse=True)
        for r in rows:self.product_table.removeRow(r)
        self.update_product_totals()

    def read_products(self):
        out=[]
        for r in range(self.product_table.rowCount()):
            vals=[self.product_table.item(r,c).text().strip() if self.product_table.item(r,c) else "" for c in range(6)]
            if not any(vals): continue
            if not vals[0]: raise ValueError(f"Product name is missing in row {r+1}.")
            qty=int(num(vals[2]) or 0)
            if qty<=0: raise ValueError(f"Quantity must be greater than zero in row {r+1}.")
            out.append({"name":vals[0],"code":vals[1],"quantity":qty,"weight":num(vals[3]),"purchase":num(vals[4]),"cbm":num(vals[5])})
        return out

    def update_product_totals(self,*_):
        try:p=self.read_products()
        except Exception:p=[]
        self.product_totals.setText(f"Products: {len(p)}   |   Weight: {sum(x['weight'] for x in p):,.3f} kg   |   Purchase: ${sum(x['purchase'] for x in p):,.2f}   |   CBM: {sum(x['cbm'] for x in p):,.4f}")

    def download_template(self):
        path,_=QFileDialog.getSaveFileName(self,"Save Excel sample","Import_Cost_Manager_Product_Template.xlsx","Excel Workbook (*.xlsx)")
        if not path:return
        try:
            from openpyxl import Workbook
            wb=Workbook(); ws=wb.active; ws.title="Products"
            ws.append(PRODUCT_HEADERS)
            for cell in ws[1]:
                cell.font=__import__("openpyxl").styles.Font(bold=True,color="FFFFFF")
                cell.fill=__import__("openpyxl").styles.PatternFill("solid",fgColor="1F5F9F")
            widths=[28,20,14,22,25,16]
            for i,width in enumerate(widths,1): ws.column_dimensions[chr(64+i)].width=width
            wb.save(path)
            QMessageBox.information(self,"Template ready","Excel sample downloaded. Fill the rows below the column headings and upload it.")
        except Exception as e: QMessageBox.critical(self,"Template error",str(e))

    def import_products(self):
        path,_=QFileDialog.getOpenFileName(self,"Upload product file","","Excel / CSV (*.xlsx *.xlsm *.csv)")
        if not path:return
        try:
            if path.lower().endswith(".csv"):
                with open(path,newline="",encoding="utf-8-sig") as f: rows=list(csv.reader(f))
            else:
                from openpyxl import load_workbook
                ws=load_workbook(path,data_only=True,read_only=True).active
                rows=list(ws.iter_rows(values_only=True))
            if not rows: raise ValueError("The file is empty.")
            headers=[str(x or "").strip().lower() for x in rows[0]]
            expected=[x.lower() for x in PRODUCT_HEADERS]
            missing=[x for x in expected if x not in headers]
            if missing: raise ValueError("Missing columns: "+", ".join(missing))
            indexes=[headers.index(x) for x in expected]
            data=[]
            for row in rows[1:]:
                vals=[row[i] if i<len(row) else "" for i in indexes]
                if not any(str(x or "").strip() for x in vals):continue
                data.append(vals)
            self.product_table.setRowCount(0)
            for vals in data:self.add_product_row(vals)
            QMessageBox.information(self,"Upload complete",f"{len(data)} product rows imported.")
        except Exception as e: QMessageBox.critical(self,"Upload failed",str(e))

    def allocation_changed(self,*_):
        idx=self.alloc_group.checkedId()
        self.selected_allocation=ALLOCATIONS[idx]
        self.hybrid_box.setVisible(idx==2)

    def sync_hybrid(self,*_):
        sender=self.sender()
        if sender is self.wp: self.cp.blockSignals(True); self.cp.setValue(100-self.wp.value()); self.cp.blockSignals(False)
        else: self.wp.blockSignals(True); self.wp.setValue(100-self.cp.value()); self.wp.blockSignals(False)
        self.hybrid_total.setText(f"Total: {self.wp.value()+self.cp.value()}%")

    def update_freight_total(self,*_):
        self.exp_total.setText("Total freight charge: "+inr(self.freight_input.value()))

    def update_profit_controls(self,*_):
        mode=self.profit_mode.currentText()
        self.profit_value.setEnabled(mode!="No profit")
        self.profit_currency.setEnabled(mode=="Fixed amount")
        self.profit_value.setSuffix(" %" if mode=="Percentage (%)" else "")
        self.profit_value_label.setText("Profit percentage" if mode=="Percentage (%)" else "Profit amount per unit")
        if mode=="Percentage (%)": self.profit_currency.setCurrentText("USD")

    def profit_settings(self):
        mode=self.profit_mode.currentText()
        return mode, self.profit_value.value(), self.profit_currency.currentText()

    def basic_data(self):
        if not self.f_name.text().strip():raise ValueError("Please enter the order name.")
        rate=num(self.f_rate.text())
        if rate<=0:raise ValueError("Please enter a valid exchange rate greater than zero.")
        return {"name":self.f_name.text().strip(),"reference":self.f_ref.text().strip(),
            "supplier":self.f_supplier.text().strip(),"country":self.f_country.text().strip(),
            "date":self.f_date.date().toString("yyyy-MM-dd"),"currency":"USD","rate":rate}

    def validate_products(self):
        p=self.read_products()
        if not p:raise ValueError("Please enter at least one product or upload an Excel / CSV file.")
        return p

    def go_next(self):
        idx=self.steps.currentIndex()
        try:
            if idx==0:self.basic_data()
            elif idx==1:self.validate_products()
            elif idx==2:
                p=self.validate_products()
                if self.selected_allocation=="Weight-based" and sum(x["weight"] for x in p)<=0:raise ValueError("Enter product weights to use Weight-based allocation.")
                if self.selected_allocation=="CBM-based" and sum(x["cbm"] for x in p)<=0:raise ValueError("Enter product CBM values to use CBM-based allocation.")
                if self.selected_allocation=="Purchase-value" and sum(x["purchase"] for x in p)<=0:raise ValueError("Enter product purchase amounts to use Purchase-value allocation.")
                if self.selected_allocation=="Hybrid" and self.wp.value()>0 and sum(x["weight"] for x in p)<=0:raise ValueError("Enter product weights because the hybrid weight contribution is greater than zero.")
                if self.selected_allocation=="Hybrid" and self.cp.value()>0 and sum(x["cbm"] for x in p)<=0:raise ValueError("Enter product CBM values because the hybrid CBM contribution is greater than zero.")
                self.make_review()
            if idx<3:
                self.steps.setCurrentIndex(idx+1); self.update_step_ui()
            else:self.save_order()
        except Exception as e:QMessageBox.warning(self,"Check details",str(e))

    def go_back(self):
        idx=self.steps.currentIndex()
        if idx>0:self.steps.setCurrentIndex(idx-1); self.update_step_ui()

    def update_step_ui(self):
        idx=self.steps.currentIndex()
        names=["BASIC DETAILS","PRODUCT ENTRY","FREIGHT & ALLOCATION","REVIEW & SAVE"]
        self.step_label.setText(f"STEP {idx+1} OF 4  •  {names[idx]}")
        self.progress.setValue(idx+1)
        self.back_btn.setEnabled(idx>0)
        self.next_btn.setText("Save order  ✓" if idx==3 else "Continue  →")
        self.next_btn.setMinimumSize(200, 60)
        self.next_btn.show()
        self.back_btn.show()
        self.save_btn.setVisible(False)
        self.set_nav(self.nav_new)

    def make_review(self):
        basic=self.basic_data(); products=self.validate_products(); freight=self.freight_input.value()
        wp=self.wp.value(); cp=self.cp.value(); mode,profit_value,profit_currency=self.profit_settings()
        if self.selected_allocation=="Hybrid" and wp+cp!=100:raise ValueError("Hybrid percentages must total 100%.")
        total_purchase_usd=sum(p["purchase"] for p in products)
        weight_total=sum(p["weight"] for p in products); cbm_total=sum(p["cbm"] for p in products); raw_purchase=total_purchase_usd
        lines=[]
        for p in products:
            if self.selected_allocation=="Weight-based":share=p["weight"]/weight_total if weight_total else 0
            elif self.selected_allocation=="CBM-based":share=p["cbm"]/cbm_total if cbm_total else 0
            elif self.selected_allocation=="Purchase-value":share=p["purchase"]/raw_purchase if raw_purchase else 0
            else:share=wp/100*(p["weight"]/weight_total if weight_total else 0)+cp/100*(p["cbm"]/cbm_total if cbm_total else 0)
            alloc_inr=freight*share
            landed_inr=p["purchase"]*basic["rate"]+alloc_inr
            landed_usd=landed_inr/basic["rate"]
            unit_usd=landed_usd/p["quantity"]
            profit_per_unit_usd=0.0
            if mode=="Percentage (%)": profit_per_unit_usd=unit_usd*profit_value/100
            elif mode=="Fixed amount": profit_per_unit_usd=profit_value if profit_currency=="USD" else profit_value/basic["rate"]
            selling_unit_usd=unit_usd+profit_per_unit_usd if mode!="No profit" else None
            lines.append((p,alloc_inr,landed_inr,landed_usd,profit_per_unit_usd,selling_unit_usd))
        total_landed_inr=sum(x[2] for x in lines); total_landed_usd=total_landed_inr/basic["rate"]
        html=f"<div style='background:#e7f4e5;padding:14px;border-radius:12px'><h2 style='color:#173f35'>🎉 {basic['name']}</h2><p>Supplier: {basic['supplier'] or '—'} &nbsp; | &nbsp; Reference: {basic['reference'] or '—'} &nbsp; | &nbsp; Date: {basic['date']}</p></div>"
        html+=f"<p><b>USD exchange rate:</b> $1 = {inr(basic['rate'])}</p>"
        html+=f"<h3>📊 Order summary</h3><p>Products: <b>{len(products)}</b> &nbsp; | &nbsp; Weight: {weight_total:,.3f} kg &nbsp; | &nbsp; CBM: {cbm_total:,.4f}</p>"
        html+=f"<p>Purchase cost: <b>${total_purchase_usd:,.2f}</b> ({inr(total_purchase_usd*basic['rate'])})<br>Total freight charge: <b>{inr(freight)}</b><br><span style='font-size:14pt;color:#18804a'><b>Final landed total: ${total_landed_usd:,.2f} &nbsp; | &nbsp; {inr(total_landed_inr)}</b></span></p>"
        html+=f"<h3>🚚 Allocation method: {self.selected_allocation}</h3>"
        if self.selected_allocation=="Hybrid":html+=f"<p>Weight: {wp}% &nbsp; | &nbsp; CBM: {cp}%</p>"
        html+="<table width='100%' cellspacing='0' cellpadding='7' border='1'><tr bgcolor='#e7f3e4'><th>Product name</th><th>Purchase cost (USD)</th><th>Final landed cost (USD)</th><th>Final landed cost (INR)</th>"
        if mode!="No profit": html+="<th>Profit / unit</th><th>Selling cost / unit</th>"
        html+="</tr>"
        for p,a,landed_inr,landed_usd,profit_usd,selling_usd in lines:
            html+=f"<tr><td>{p['name']}</td><td>${p['purchase']:,.2f}</td><td><b>${landed_usd:,.2f}</b></td><td><b>{inr(landed_inr)}</b></td>"
            if mode!="No profit":html+=f"<td>${profit_usd:,.2f} / unit</td><td>${selling_usd:,.2f} ({inr(selling_usd*basic['rate'])})</td>"
            html+="</tr>"
        html+="</table>"
        if mode!="No profit":
            label=f"{profit_value:,.2f}%" if mode=="Percentage (%)" else f"{profit_value:,.2f} {profit_currency} per unit"
            html+=f"<p><b>Optional profit setting:</b> {mode} — {label}</p>"
        html+="<p style='color:#708078'>Profit and selling price are optional. Landed cost is calculated independently.</p>"
        self.review_summary.setHtml(html)

    def save_order(self):
        try:
            basic=self.basic_data(); products=self.validate_products(); freight=self.freight_input.value()
            if self.selected_allocation=="Hybrid" and self.wp.value()+self.cp.value()!=100:raise ValueError("Hybrid percentages must total 100%.")
            if self.selected_allocation=="Hybrid" and self.wp.value()>0 and sum(x["weight"] for x in products)<=0:raise ValueError("Enter product weights because the hybrid weight contribution is greater than zero.")
            if self.selected_allocation=="Hybrid" and self.cp.value()>0 and sum(x["cbm"] for x in products)<=0:raise ValueError("Enter product CBM values because the hybrid CBM contribution is greater than zero.")
            mode,profit_value,profit_currency=self.profit_settings()
            oid=self.db.save_order(basic,products,freight,self.selected_allocation,self.wp.value(),self.cp.value(),mode,profit_value,profit_currency)
            self.order_id=oid
            QMessageBox.information(self,"Saved",f"Import order saved successfully.\nOrder ID: {oid}")
            self.start_new(); self.show_existing()
        except Exception as e:QMessageBox.critical(self,"Save failed",str(e))

    def start_new(self):
        self.order_id=None
        self.f_name.clear(); self.f_ref.clear(); self.f_supplier.clear(); self.f_country.clear(); self.f_rate.clear()
        self.f_date.setDate(date.today())
        self.product_table.setRowCount(0); self.update_product_totals()
        self.freight_input.setValue(0); self.profit_mode.setCurrentIndex(0); self.profit_value.setValue(0); self.profit_currency.setCurrentText("USD")
        self.alloc_radios[0].setChecked(True); self.allocation_changed()
        self.wp.setValue(50); self.cp.setValue(50)
        self.steps.setCurrentIndex(0); self.update_step_ui()
        self.stack.setCurrentWidget(self.wizard); self.set_nav(self.nav_new)

    def build_existing(self):
        w,l=self.page("Existing import orders","Open an order to view its product-wise landed cost and export the report.")
        top=QHBoxLayout()
        self.search=QLineEdit(); self.search.setPlaceholderText("Search order, reference or supplier")
        self.search.textChanged.connect(self.refresh_orders)
        refresh=QPushButton("Refresh"); refresh.setProperty("secondary",True); refresh.clicked.connect(self.refresh_orders)
        top.addWidget(self.search,1); top.addWidget(refresh); l.addLayout(top)
        self.orders_table=QTableWidget(0,7); self.orders_table.setHorizontalHeaderLabels(["ID","Order name","Reference","Supplier","Date","Purchase (USD)","Landed (USD / INR)"])
        self.orders_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.orders_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.orders_table.setEditTriggers(QAbstractItemView.NoEditTriggers); self.orders_table.doubleClicked.connect(self.open_order)
        l.addWidget(self.orders_table,1)
        row=QHBoxLayout()
        openb=QPushButton("Open selected order"); openb.clicked.connect(self.open_order)
        pdf=QPushButton("Export PDF"); pdf.setProperty("secondary",True); pdf.clicked.connect(lambda:self.export_selected("pdf"))
        excel=QPushButton("Export Excel"); excel.setProperty("secondary",True); excel.clicked.connect(lambda:self.export_selected("xlsx"))
        csvb=QPushButton("Export CSV"); csvb.setProperty("secondary",True); csvb.clicked.connect(lambda:self.export_selected("csv"))
        deleteb=QPushButton("Delete selected order"); deleteb.setProperty("danger",True); deleteb.clicked.connect(self.delete_selected)
        row.addWidget(openb); row.addWidget(deleteb); row.addStretch(); row.addWidget(pdf); row.addWidget(excel); row.addWidget(csvb); l.addLayout(row)
        self.stack.addWidget(w)

    def refresh_orders(self,*_):
        if not hasattr(self,"orders_table"):return
        q=self.search.text().lower() if hasattr(self,"search") else ""
        rows=[r for r in self.db.orders() if q in " ".join(str(r[k] or "") for k in ["name","reference","supplier"]).lower()]
        self.orders_table.setRowCount(0)
        for data in rows:
            r=self.orders_table.rowCount(); self.orders_table.insertRow(r)
            purchase=data["total_purchase"]
            vals=[data["id"],data["name"],data["reference"],data["supplier"],data["order_date"],f"${purchase:,.2f}",f"${data['landed_total']/data['exchange_rate']:,.2f} / {inr(data['landed_total'])}"]
            for c,v in enumerate(vals):self.orders_table.setItem(r,c,QTableWidgetItem(str(v or "")))

    def selected_order_id(self):
        r=self.orders_table.currentRow()
        return int(self.orders_table.item(r,0).text()) if r>=0 and self.orders_table.item(r,0) else None

    def show_existing(self):
        self.stack.setCurrentIndex(1); self.refresh_orders(); self.set_nav(self.nav_view)

    def open_order(self,*_):
        oid=self.selected_order_id()
        if not oid:return QMessageBox.information(self,"Select order","Please select an order.")
        order=self.db.order(oid); products=self.db.products(oid)
        rate=order["exchange_rate"] or 1
        text=f"<h2>{order['name']}</h2><p>Reference: {order['reference'] or '—'} | Supplier: {order['supplier'] or '—'} | Date: {order['order_date']}</p>"
        text+=f"<p>Allocation: <b>{order['allocation']}</b> | USD rate: {inr(rate)} per $1 | Total freight: {inr(order['freight_charge'] or 0)}</p>"
        has_profit=order['profit_mode']!="No profit"
        text+="<table width='100%' border='1' cellspacing='0' cellpadding='7'><tr><th>Product name</th><th>Purchase cost (USD)</th><th>Final landed cost (USD)</th><th>Final landed cost (INR)</th>"
        if has_profit:text+="<th>Profit / unit</th><th>Selling cost / unit</th>"
        text+="</tr>"
        for p in products:
            landed_usd=p['landed']/rate; unit_usd=landed_usd/(p['quantity'] or 1)
            profit_usd=(unit_usd*order['profit_value']/100 if order['profit_mode']=="Percentage (%)" else (order['profit_value'] if order['profit_currency']=="USD" else order['profit_value']/rate)) if has_profit else 0
            text+=f"<tr><td>{p['name']}</td><td>${p['purchase']:,.2f}</td><td>${landed_usd:,.2f}</td><td>{inr(p['landed'])}</td>"
            if has_profit:text+=f"<td>${profit_usd:,.2f}</td><td>${unit_usd+profit_usd:,.2f} ({inr((unit_usd+profit_usd)*rate)})</td>"
            text+="</tr>"
        text+=f"</table><h3>Final landed total: ${order['landed_total']/rate:,.2f} | {inr(order['landed_total'])}</h3>"
        if has_profit: text+=f"<p>Optional profit: {order['profit_mode']} — {order['profit_value']} {order['profit_currency']} per unit where applicable</p>"
        dlg=QMessageBox(self); dlg.setWindowTitle("Import order details"); dlg.setTextFormat(Qt.RichText); dlg.setText(text); dlg.setStandardButtons(QMessageBox.Ok); dlg.exec()

    def show_delete_orders(self):
        self.stack.setCurrentIndex(1); self.refresh_orders(); self.set_nav(self.nav_delete)
        QMessageBox.information(self,"Delete order","Select an order from the list, then click Delete selected order.")

    def delete_selected(self):
        self.stack.setCurrentIndex(1); self.refresh_orders(); self.set_nav(self.nav_delete)
        oid=self.selected_order_id()
        if not oid:return QMessageBox.information(self,"Delete order","Select an order in the list first.")
        if QMessageBox.question(self,"Confirm delete",f"Delete order ID {oid}? This cannot be undone.")==QMessageBox.Yes:
            self.db.delete(oid); self.refresh_orders()

    def backup_restore(self):
        self.set_nav(self.nav_backup)
        choice=QMessageBox(self); choice.setWindowTitle("Backup / Restore"); choice.setText("Choose an action.")
        backup=choice.addButton("Create backup",QMessageBox.AcceptRole)
        restore=choice.addButton("Restore backup",QMessageBox.DestructiveRole)
        choice.addButton(QMessageBox.Cancel); choice.exec()
        if choice.clickedButton()==backup:
            path,_=QFileDialog.getSaveFileName(self,"Save database backup","ImportCostManager_Backup.db","Database (*.db)")
            if path:
                self.db.conn.commit(); shutil.copy2(DB_PATH,path); QMessageBox.information(self,"Backup created","Backup saved successfully.")
        elif choice.clickedButton()==restore:
            path,_=QFileDialog.getOpenFileName(self,"Select backup","","Database (*.db)")
            if path and QMessageBox.question(self,"Restore backup","This replaces the current local database. Continue?")==QMessageBox.Yes:
                self.db.conn.close(); shutil.copy2(path,DB_PATH); self.db=Database(); self.refresh_orders()
                QMessageBox.information(self,"Restored","Backup restored successfully.")

    def export_selected(self,kind):
        oid=self.selected_order_id()
        if not oid:return QMessageBox.information(self,"Select order","Please select an order first.")
        order=self.db.order(oid); products=self.db.products(oid); rate=order["exchange_rate"] or 1
        default=f"{order['name'].replace(' ','_')}_landed_cost"
        has_profit=order["profit_mode"]!="No profit"
        headers=["Product name","Purchase cost USD","Final landed cost USD","Final landed cost INR"]
        if has_profit: headers += ["Profit per unit USD","Selling cost per unit USD","Selling cost per unit INR"]
        rows=[]
        for p in products:
            landed_usd=p["landed"]/rate; unit_usd=landed_usd/(p["quantity"] or 1)
            profit_usd=(unit_usd*order["profit_value"]/100 if order["profit_mode"]=="Percentage (%)" else (order["profit_value"] if order["profit_currency"]=="USD" else order["profit_value"]/rate)) if has_profit else 0
            row=[p["name"],p["purchase"],landed_usd,p["landed"]]
            if has_profit: row += [profit_usd,unit_usd+profit_usd,(unit_usd+profit_usd)*rate]
            rows.append(row)
        if kind=="csv":
            path,_=QFileDialog.getSaveFileName(self,"Export CSV",default+".csv","CSV (*.csv)")
            if not path:return
            with open(path,"w",newline="",encoding="utf-8-sig") as f:
                w=csv.writer(f); w.writerow(["Order",order["name"]]); w.writerow(["USD to INR",rate]); w.writerow(["Total freight INR",order["freight_charge"] or 0]); w.writerow([]); w.writerow(headers); w.writerows(rows)
            QMessageBox.information(self,"Exported","CSV report saved.")
        elif kind=="xlsx":
            path,_=QFileDialog.getSaveFileName(self,"Export Excel",default+".xlsx","Excel (*.xlsx)")
            if not path:return
            try:
                from openpyxl import Workbook
                wb=Workbook(); ws=wb.active; ws.title="Landed Cost"
                ws.append(["Order",order["name"]]); ws.append(["USD to INR",rate]); ws.append(["Total freight charge (INR)",order["freight_charge"] or 0]); ws.append([]); ws.append(headers)
                for row in rows:ws.append(row)
                wb.save(path); QMessageBox.information(self,"Exported","Excel report saved.")
            except Exception as e:QMessageBox.critical(self,"Export failed",str(e))
        else:
            path,_=QFileDialog.getSaveFileName(self,"Export PDF",default+".pdf","PDF (*.pdf)")
            if not path:return
            try:
                from reportlab.lib import colors
                from reportlab.lib.pagesizes import A4, landscape
                from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
                from reportlab.lib.styles import getSampleStyleSheet
                doc=SimpleDocTemplate(path,pagesize=landscape(A4)); st=getSampleStyleSheet()
                data=[headers]+[[r[0],f"${r[1]:,.2f}",f"${r[2]:,.2f}",f"₹{r[3]:,.2f}"] + ([f"${r[4]:,.2f}",f"${r[5]:,.2f}",f"₹{r[6]:,.2f}"] if has_profit else []) for r in rows]
                table=Table(data,repeatRows=1)
                table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#58A66C")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.4,colors.grey),("FONTSIZE",(0,0),(-1,-1),9),("PADDING",(0,0),(-1,-1),8)]))
                doc.build([Paragraph(order["name"],st["Title"]),Paragraph(f"USD rate: ₹{rate:,.4f} per $1 | Total freight: ₹{(order['freight_charge'] or 0):,.2f}",st["Normal"]),Spacer(1,14),table,Spacer(1,12),Paragraph(f"Final landed total: ${order['landed_total']/rate:,.2f} | ₹{order['landed_total']:,.2f}",st["Heading2"])])
                QMessageBox.information(self,"Exported","PDF report saved.")
            except Exception as e:QMessageBox.critical(self,"Export failed",str(e))

def main():
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    win=MainWindow(); win.show()
    sys.exit(app.exec())

if __name__=="__main__":main()
