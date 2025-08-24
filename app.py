import os
import requests
import gspread
from flask import Flask, request

app = Flask(__name__)

# ====== Configuración ======
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "mi_token_de_verificacion")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
SHEET_ID = os.getenv("SHEET_ID")
SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "service_account.json")

# Conectar Google Sheets
gc = gspread.service_account(filename=SERVICE_ACCOUNT_FILE)
sheet = gc.open_by_key(SHEET_ID).sheet1  # usar la primera hoja

# ====== Funciones ======
def normalize_number(number):
    return str(number).replace("+", "").replace(" ", "")

def get_client_points(phone):
    records = sheet.get_all_records()
    for r in records:
        if normalize_number(r["Numero"]) == normalize_number(phone):
            return r["PuntosTotales"]
    return 0

def send_whatsapp_message(to, message):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    data = {
        "messaging_product": "whatsapp",
        "to": normalize_number(to),
        "text": {"body": message}
    }
    requests.post(url, headers=headers, json=data)

# ====== Webhook de verificación (Meta) ======
@app.route("/webhook", methods=["GET"])
def verify():
    if request.args.get("hub.verify_token") == VERIFY_TOKEN:
        return request.args.get("hub.challenge")
    return "Token inválido", 403

# ====== Webhook para recibir mensajes ======
@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json()
    try:
        messages = data["entry"][0]["changes"][0]["value"].get("messages", [])
        for msg in messages:
            from_number = msg["from"]
            text = msg["text"]["body"].lower()
            if "puntos" in text:
                points = get_client_points(from_number)
                send_whatsapp_message(from_number, f"Tienes {points} puntos acumulados 🎉")
            else:
                send_whatsapp_message(from_number, "Escribe 'puntos' para consultar tu saldo.")
    except:
        pass
    return "ok", 200

@app.route("/")
def home():
    return "Bot de WhatsApp corriendo ✅"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

@app.route("/admin/agregar_puntos", methods=["POST"])
def admin_add_points():
    # Seguridad: token secreto para autorizar solicitudes
    ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "mi_token_admin")
    if request.headers.get("X-Admin-Token") != ADMIN_TOKEN:
        return {"error": "Unauthorized"}, 401

    data = request.get_json()
    phone = data.get("phone")
    delta = int(data.get("delta", 0))
    nombre = data.get("nombre", "Cliente")

    # Buscar fila en la hoja
    records = sheet.get_all_records()
    row_num = None
    for idx, r in enumerate(records, start=2):  # fila 2 en adelante
        if str(r["Numero"]) == str(phone):
            row_num = idx
            break

    if row_num:
        # Actualizar PuntosTotales
        current_points = int(sheet.cell(row_num, 3).value)
        new_points = current_points + delta
        sheet.update_cell(row_num, 3, new_points)
    else:
        # Si no existe, crea fila nueva
        row_num = len(records) + 2
        new_points = delta
        sheet.update(f"A{row_num}:C{row_num}", [[phone, nombre, new_points]])

    # Enviar WhatsApp
    send_whatsapp_message(phone, f"¡{nombre}! ✅ Sumamos {delta} puntos. Ahora tienes {new_points} puntos 🎉")

    return {"ok": True, "new_total": new_points}, 200
