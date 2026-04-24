# Crypto & Commodities Price Widget

Elegancki, minimalistyczny widżet na pulpit systemu Windows, wyświetlający aktualne kursy kryptowalut, surowców oraz walut w czasie rzeczywistym.

## Funkcje

- **Pływający widżet:** Zawsze widoczny (opcjonalnie) w prawym górnym rogu ekranu.
- **Ciemny motyw:** Nowoczesny design z półprzezroczystym tłem.
- **Obsługiwane aktywa:**
  - BTC/PLN & BTC/USD (dane z Binance)
  - ETH/PLN (dane z Binance)
  - Złoto w PLN za gram (obliczane na podstawie cen światowych i kursu USD/PLN)
  - Ropa Brent w USD (Yahoo Finance)
  - Kurs USD/PLN (Yahoo Finance)
- **Interaktywne wykresy:** Kliknij dowolne aktywo, aby otworzyć okno z wykresem historycznym.
- **Zaawansowany Tracer:** Ruch myszką po wykresie pokazuje dokładną datę, godzinę oraz cenę w pływającym dymku.
- **Tryb "Zawsze na wierzchu":** Możliwość przypięcia widżetu nad innymi oknami (zapamiętywane po restarcie).
- **Brak ikony na pasku zadań:** Widżet działa dyskretnie w tle.

## Wymagania

Aplikacja wymaga zainstalowanego Pythona w wersji 3.x oraz bibliotek wymienionych w pliku `requirements.txt`.

## Instalacja

1. Sklonuj repozytorium lub pobierz pliki.
2. Zainstaluj wymagane biblioteki:
   ```bash
   pip install -r requirements.txt
   ```

## Uruchomienie

Uruchom główny plik skryptu:
```bash
python price_widget.py
```

## Obsługa

- **Przeciąganie:** Kliknij i przytrzymaj lewy przycisk myszy na widżecie, aby go przesunąć.
- **Wykresy:** Kliknij w nazwę aktywa, aby zobaczyć historię cen.
- **Przypinanie:** Kliknij kółeczko (●) obok przycisku zamknięcia, aby przełączyć tryb "Zawsze na wierzchu". Niebieski kolor oznacza, że widżet jest przypięty.
- **Zamykanie:** Użyj przycisku (✕) w prawym górnym rogu.

---
Stworzone przy pomocy Antigravity.
