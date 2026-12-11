from theme import app_icon

app_icon(256).save("assets/kuha.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
