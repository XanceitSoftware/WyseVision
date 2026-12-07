# Handleiding bouwen

De PDF staat in `docs/Wysevision-handleiding.pdf`. Opnieuw bouwen (Debian/Ubuntu):

    sudo apt install python3-reportlab python3-fonttools fonts-inter
    python3 docs/handleiding/otf2ttf.py     # Inter omzetten naar TTF voor reportlab (eenmalig)
    python3 docs/handleiding/build.py

De tekst staat in `content.py`; de schermafbeeldingen in `img/` (verzonnen zenders en programma's).
