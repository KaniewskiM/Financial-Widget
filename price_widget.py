import sys
import datetime
import requests
import json
import os
import pandas as pd
import yfinance as yf
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QPushButton, QFrame, QDateEdit, QSizePolicy)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QDate, QPoint
from PyQt6.QtGui import QColor, QFont, QCursor

import matplotlib
matplotlib.use('QtAgg')
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.dates as mdates
import numpy as np

# Ticker mapping
ASSET_MAPPING = {
    "BTC/PLN": "BINANCE_BTCPLN",
    "BTC/USD": "BINANCE_BTCUSDT",
    "ETH/PLN": "BINANCE_ETHPLN",
    "Ropa Brent (USD)": "BZ=F",
    "USD/PLN": "USDPLN=X",
    "Złoto (g)": "CALC_GOLD_PLN"
}

class DataFetcher(QThread):
    data_fetched = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def run(self):
        prices = {}
        for name, ticker_symbol in ASSET_MAPPING.items():
            try:
                if ticker_symbol.startswith("BINANCE_"):
                    symbol = ticker_symbol.replace("BINANCE_", "")
                    resp = requests.get(f"https://api.binance.com/api/v3/ticker/price?symbol={symbol}")
                    if resp.status_code == 200:
                        prices[name] = float(resp.json()['price'])
                    else:
                        prices[name] = None
                        
                elif ticker_symbol == "CALC_GOLD_PLN":
                    # Calculate Gold price in PLN per gram: (GC=F / 31.1035) * USDPLN=X
                    gold_tick = yf.Ticker("GC=F")
                    usd_tick = yf.Ticker("USDPLN=X")
                    g_hist = gold_tick.history(period="1d")
                    u_hist = usd_tick.history(period="1d")
                    if not g_hist.empty and not u_hist.empty:
                        gold_price_usd_oz = g_hist['Close'].iloc[-1]
                        usd_pln = u_hist['Close'].iloc[-1]
                        prices[name] = (gold_price_usd_oz / 31.1035) * usd_pln
                    else:
                        prices[name] = None
                        
                else: # yfinance
                    ticker = yf.Ticker(ticker_symbol)
                    # Try to get real-time price from info first
                    price = ticker.info.get('regularMarketPrice') or ticker.info.get('currentPrice')
                    
                    if price is None:
                        # Fallback to history if info is empty
                        hist = ticker.history(period="1d")
                        if not hist.empty:
                            price = hist['Close'].iloc[-1]
                    
                    prices[name] = price
                        
            except Exception as e:
                print(f"Error fetching {name}: {e}")
                prices[name] = None
                
        self.data_fetched.emit(prices)

class ChartFetcher(QThread):
    data_fetched = pyqtSignal(pd.DataFrame)
    error_occurred = pyqtSignal(str)

    def __init__(self, asset_name, start_date, end_date):
        super().__init__()
        self.asset_name = asset_name
        self.start_date = start_date
        self.end_date = end_date

    def run(self):
        ticker_symbol = ASSET_MAPPING.get(self.asset_name)
        if not ticker_symbol:
            self.error_occurred.emit("Unknown asset")
            return
            
        # Calculate number of days to determine interval
        start = datetime.datetime.strptime(self.start_date, "%Y-%m-%d")
        end = datetime.datetime.strptime(self.end_date, "%Y-%m-%d")
        delta_days = (end - start).days
        
        # Select interval
        if delta_days <= 7:
            binance_interval = "1h"
            yahoo_interval = "1h"
        elif delta_days <= 31:
            binance_interval = "4h"
            yahoo_interval = "1h" # Yahoo doesn't have 4h easily for all
        else:
            binance_interval = "1d"
            yahoo_interval = "1d"

        try:
            if ticker_symbol == "CALC_GOLD_PLN":
                df = self.fetch_calc_gold(self.start_date, self.end_date, yahoo_interval)
                self.data_fetched.emit(df)
            elif ticker_symbol.startswith("BINANCE_"):
                symbol = ticker_symbol.replace("BINANCE_", "")
                df = self.fetch_binance(symbol, self.start_date, self.end_date, binance_interval)
                self.data_fetched.emit(df)
            else:
                df = yf.download(ticker_symbol, start=self.start_date, end=self.end_date, interval=yahoo_interval, progress=False)
                if df.empty:
                    self.error_occurred.emit("No data found for the given period.")
                else:
                    if isinstance(df.columns, pd.MultiIndex):
                        df = df['Close']
                    else:
                        df = df[['Close']]
                    self.data_fetched.emit(df)
        except Exception as e:
            self.error_occurred.emit(str(e))

    def fetch_binance(self, symbol, start_date, end_date, interval):
        start = int(datetime.datetime.strptime(start_date, "%Y-%m-%d").timestamp() * 1000)
        end = int(datetime.datetime.strptime(end_date, "%Y-%m-%d").timestamp() * 1000)
        url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&startTime={start}&endTime={end}&limit=1000"
        resp = requests.get(url)
        if resp.status_code == 200:
            data = resp.json()
            if not data:
                return pd.DataFrame()
            df = pd.DataFrame(data, columns=['Open time', 'Open', 'High', 'Low', 'Close', 'Volume', 'Close time', 'Quote asset volume', 'Number of trades', 'Taker buy base asset volume', 'Taker buy quote asset volume', 'Ignore'])
            df['Close'] = df['Close'].astype(float)
            df['Date'] = pd.to_datetime(df['Open time'], unit='ms')
            df.set_index('Date', inplace=True)
            return df[['Close']]
        return pd.DataFrame()

    def fetch_calc_gold(self, start_date, end_date, interval):
        # Download Gold Futures and USD/PLN
        g_df = yf.download("GC=F", start=start_date, end=end_date, interval=interval, progress=False)
        u_df = yf.download("USDPLN=X", start=start_date, end=end_date, interval=interval, progress=False)
        
        if g_df.empty or u_df.empty:
            return pd.DataFrame()
            
        # Extract Close prices
        if isinstance(g_df.columns, pd.MultiIndex): g_df = g_df['Close']
        if isinstance(u_df.columns, pd.MultiIndex): u_df = u_df['Close']
        
        # Join dataframes
        combined = pd.concat([g_df, u_df], axis=1, join='inner')
        combined.columns = ['Gold', 'USDPLN']
        
        # Calculate PLN per gram
        combined['Close'] = (combined['Gold'] / 31.1035) * combined['USDPLN']
        return combined[['Close']]

class ChartWindow(QWidget):
    def __init__(self, asset_name):
        super().__init__()
        self.asset_name = asset_name
        self.setWindowTitle(f"Wykres - {asset_name}")
        self.resize(800, 600)
        self.setStyleSheet("""
            QWidget {
                background-color: #1e1e1e;
                color: #ffffff;
            }
            QPushButton {
                background-color: #333333;
                border: 1px solid #555555;
                padding: 5px 15px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #444444;
            }
            QDateEdit {
                background-color: #333333;
                border: 1px solid #555555;
                padding: 4px;
                color: white;
            }
        """)

        layout = QVBoxLayout(self)

        toolbar = QHBoxLayout()
        self.btn_week = QPushButton("Tydzień")
        self.btn_month = QPushButton("Miesiąc")
        self.btn_year = QPushButton("Rok")
        self.date_start = QDateEdit(QDate.currentDate().addDays(-30))
        self.date_start.setCalendarPopup(True)
        self.date_end = QDateEdit(QDate.currentDate())
        self.date_end.setCalendarPopup(True)
        self.btn_custom = QPushButton("Pokaż zakres")
        
        self.btn_week.clicked.connect(lambda: self.load_preset_range(7))
        self.btn_month.clicked.connect(lambda: self.load_preset_range(30))
        self.btn_year.clicked.connect(lambda: self.load_preset_range(365))
        self.btn_custom.clicked.connect(self.load_custom_range)

        toolbar.addWidget(self.btn_week)
        toolbar.addWidget(self.btn_month)
        toolbar.addWidget(self.btn_year)
        toolbar.addStretch()
        toolbar.addWidget(QLabel("Od:"))
        toolbar.addWidget(self.date_start)
        toolbar.addWidget(QLabel("Do:"))
        toolbar.addWidget(self.date_end)
        toolbar.addWidget(self.btn_custom)
        layout.addLayout(toolbar)

        self.figure = Figure(facecolor='#1e1e1e')
        self.canvas = FigureCanvas(self.figure)
        layout.addWidget(self.canvas)
        
        self.ax = self.figure.add_subplot(111)
        self.ax.set_facecolor('#1e1e1e')
        self.ax.tick_params(colors='white')
        for spine in self.ax.spines.values():
            spine.set_color('#555555')
            
        self.status_label = QLabel("Ładowanie danych...")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_label)

        # Initial load based on asset type
        # Crypto and Oil -> 3 days, Others -> 30 days
        if "BTC" in asset_name or "ETH" in asset_name or "Ropa" in asset_name:
            self.load_preset_range(3)
        else:
            self.load_preset_range(30)
            
        # Connect hover event
        self.canvas.mpl_connect("motion_notify_event", self.on_hover)
        self.df = pd.DataFrame() # Store data for hover reference
        self.v_line = None # Reference to the tracer line
        self.hover_anno = None # Reference to the floating text box

    def on_hover(self, event):
        if event.inaxes == self.ax and not self.df.empty:
            # Find nearest x value
            x_mouse = event.xdata
            # Convert index to ordinal for comparison if needed
            x_data = mdates.date2num(self.df.index)
            
            idx = np.searchsorted(x_data, x_mouse)
            if idx > 0 and (idx == len(x_data) or abs(x_mouse - x_data[idx-1]) < abs(x_mouse - x_data[idx])):
                idx -= 1
            
            if idx < len(self.df):
                date_str = self.df.index[idx].strftime('%d.%m.%Y %H:%M')
                price = self.df.iloc[idx, 0]
                text = f"{date_str}\n{price:,.2f}"
                
                # Update vertical line position
                if self.v_line is None:
                    self.v_line = self.ax.axvline(x=x_data[idx], color='white', linestyle='--', alpha=0.3)
                else:
                    self.v_line.set_xdata([x_data[idx], x_data[idx]])
                    self.v_line.set_visible(True)

                # Update floating annotation
                if self.hover_anno is None:
                    self.hover_anno = self.ax.annotate(text, xy=(x_data[idx], event.ydata),
                                                       xytext=(10, 10), textcoords="offset points",
                                                       color="#00d2ff", fontweight="bold",
                                                       bbox=dict(boxstyle="round", fc="#0f0f0f", ec="#555555", alpha=0.8))
                else:
                    self.hover_anno.set_text(text)
                    self.hover_anno.xy = (x_data[idx], event.ydata)
                    self.hover_anno.set_visible(True)
                
                self.canvas.draw_idle()
        else:
            if self.v_line: self.v_line.set_visible(False)
            if self.hover_anno: self.hover_anno.set_visible(False)
            self.canvas.draw_idle()

    def load_preset_range(self, days):
        end = datetime.date.today()
        start = end - datetime.timedelta(days=days)
        self.date_start.setDate(start)
        self.date_end.setDate(end)
        self.fetch_data(start.strftime("%Y-%m-%d"), (end + datetime.timedelta(days=1)).strftime("%Y-%m-%d"))

    def load_custom_range(self):
        start = self.date_start.date().toString("yyyy-MM-dd")
        end_date = self.date_end.date().addDays(1)
        end = end_date.toString("yyyy-MM-dd")
        self.fetch_data(start, end)

    def fetch_data(self, start, end):
        self.status_label.setText("Pobieranie danych...")
        self.ax.clear()
        self.canvas.draw()
        
        self.fetcher = ChartFetcher(self.asset_name, start, end)
        self.fetcher.data_fetched.connect(self.plot_data)
        self.fetcher.error_occurred.connect(self.show_error)
        self.fetcher.start()

    def plot_data(self, df):
        self.status_label.setText("")
        self.ax.clear()
        
        if df.empty:
            self.show_error("Brak danych do wyświetlenia.")
            self.df = pd.DataFrame()
            return

        self.df = df # Store for hover
        df.index = pd.to_datetime(df.index)
        
        if isinstance(df, pd.Series):
            y_data = df
        elif 'Close' in df.columns:
            y_data = df['Close']
        else:
            y_data = df.iloc[:, 0]
            
        self.ax.plot(df.index, y_data, color='#00d2ff', linewidth=2)
        
        # Reset hover tracer reference
        self.v_line = None
        self.hover_anno = None
        
        self.ax.set_facecolor('#1e1e1e')
        self.ax.tick_params(colors='white')
        for spine in self.ax.spines.values():
            spine.set_color('#555555')
            
        self.ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
        self.figure.autofmt_xdate()
        self.ax.grid(True, linestyle='--', alpha=0.3, color='#888888')
        self.ax.set_title(f"Historia ceny: {self.asset_name}", color='white', pad=15)
        
        self.figure.tight_layout()
        self.canvas.draw()

    def show_error(self, message):
        self.status_label.setText(f"Błąd: {message}")


class AssetButton(QFrame):
    clicked = pyqtSignal()

    def __init__(self, name):
        super().__init__()
        self.name = name
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 10, 15, 10)
        
        self.lbl_name = QLabel(name)
        self.lbl_name.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        self.lbl_name.setStyleSheet("color: #ffffff; background: transparent; border: none;")
        
        self.lbl_price = QLabel("Ładowanie...")
        self.lbl_price.setFont(QFont("Segoe UI", 11))
        self.lbl_price.setStyleSheet("color: #aaaaaa; background: transparent; border: none;")
        self.lbl_price.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        
        layout.addWidget(self.lbl_name)
        layout.addStretch()
        layout.addWidget(self.lbl_price)
        
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setStyleSheet("""
            QFrame {
                background-color: transparent;
                border: none;
                border-bottom: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 0px;
            }
            QFrame:hover {
                background-color: rgba(255, 255, 255, 0.05);
            }
        """)

    def set_price(self, price_str):
        self.lbl_price.setText(price_str)
        self.lbl_price.setStyleSheet("color: #00d2ff; background: transparent; border: none;")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            super().mousePressEvent(event)


class PriceWidget(QWidget):
    def __init__(self):
        super().__init__()
        
        self.config_path = "widget_config.json"
        self.always_on_top = self.load_config()
        
        # Window settings: Tool hides from taskbar, Frameless removes border
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
            
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.dragPos = QPoint()
        
        self.setup_ui()
        self.position_widget()
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.fetch_data)
        self.timer.start(60000)
        
        self.fetch_data()
        self.chart_windows = []

    def load_config(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r') as f:
                    data = json.load(f)
                    return data.get("always_on_top", False)
            except:
                return False
        return False

    def save_config(self):
        try:
            with open(self.config_path, 'w') as f:
                json.dump({"always_on_top": self.always_on_top}, f)
        except:
            pass

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        
        self.frame = QFrame(self)
        self.frame.setStyleSheet("""
            QFrame {
                background-color: rgba(15, 15, 15, 220);
                border-radius: 12px;
                border: 1px solid rgba(255, 255, 255, 0.1);
            }
        """)
        frame_layout = QVBoxLayout(self.frame)
        frame_layout.setContentsMargins(0, 0, 0, 5)
        frame_layout.setSpacing(0)
        
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(15, 10, 10, 10)
        
        title = QLabel("Rynki")
        title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title.setStyleSheet("color: white; background: transparent; border: none;")
        
        # Pin (Always on Top) toggle button
        self.btn_pin = QPushButton("●")
        self.btn_pin.setFixedSize(24, 24)
        self.btn_pin.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.update_pin_style()
        self.btn_pin.clicked.connect(self.toggle_always_on_top)
        
        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedSize(24, 24)
        self.btn_close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_close.setStyleSheet("""
            QPushButton {
                color: #aaaaaa;
                background-color: transparent;
                border: none;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                color: white;
                background-color: rgba(255, 50, 50, 150);
                border-radius: 12px;
            }
        """)
        self.btn_close.clicked.connect(QApplication.instance().quit)
        
        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(self.btn_pin)
        header_layout.addWidget(self.btn_close)
        
        header_widget = QWidget()
        header_widget.setStyleSheet("background: transparent; border: none;")
        header_widget.setLayout(header_layout)
        frame_layout.addWidget(header_widget)
        
        self.asset_buttons = {}
        for asset in ASSET_MAPPING.keys():
            btn = AssetButton(asset)
            btn.clicked.connect(lambda a=asset: self.open_chart(a))
            self.asset_buttons[asset] = btn
            frame_layout.addWidget(btn)
            
        main_layout.addWidget(self.frame)
        self.setFixedWidth(280)

    def update_pin_style(self):
        color = "#00d2ff" if self.always_on_top else "#aaaaaa"
        self.btn_pin.setStyleSheet(f"""
            QPushButton {{
                color: {color};
                background-color: transparent;
                border: none;
                font-size: 18px;
            }}
            QPushButton:hover {{
                color: white;
                background-color: rgba(255, 255, 255, 0.1);
                border-radius: 12px;
            }}
        """)

    def toggle_always_on_top(self):
        self.always_on_top = not self.always_on_top
        self.save_config()
        self.update_pin_style()
        
        # Update window flags
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
            
        # Re-apply flags (requires re-showing)
        self.setWindowFlags(flags)
        self.show()

    def position_widget(self):
        screen = QApplication.primaryScreen().geometry()
        x = screen.width() - 320
        y = 50
        if x < 0: x = 50
        self.move(x, y)

    def fetch_data(self):
        self.fetcher = DataFetcher()
        self.fetcher.data_fetched.connect(self.update_prices)
        self.fetcher.error_occurred.connect(lambda e: print(f"Fetch error: {e}"))
        self.fetcher.start()

    def update_prices(self, prices):
        for name, price in prices.items():
            if name in self.asset_buttons:
                if price is not None:
                    if price > 1000:
                        formatted_price = f"{price:,.2f}".replace(",", " ")
                    else:
                        formatted_price = f"{price:.2f}"
                    self.asset_buttons[name].set_price(formatted_price)
                else:
                    self.asset_buttons[name].set_price("Brak danych")

    def open_chart(self, asset_name):
        chart_win = ChartWindow(asset_name)
        chart_win.show()
        self.chart_windows.append(chart_win)

    # Window dragging logic
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragPos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.dragPos)
            event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # Ensure closing a chart window doesn't quit the entire application
    app.setQuitOnLastWindowClosed(False)
    
    font = QFont("Segoe UI", 10)
    app.setFont(font)
    
    widget = PriceWidget()
    widget.show()
    sys.exit(app.exec())
