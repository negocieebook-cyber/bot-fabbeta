import urllib.request
import urllib.parse

msg = urllib.parse.quote("Bot FabriqBeta conectado com sucesso! Iniciando monitoramento da aba Degen...")
token = "8531551406:AAFj5I-WiKCVbu61HQcalqMH2rmbHBOMvQY"
chat_id = "201804194"
url = "https://api.telegram.org/bot" + token + "/sendMessage?chat_id=" + chat_id + "&text=" + msg
r = urllib.request.urlopen(url)
data = r.read()
if b'"ok":true' in data:
    print("Mensagem enviada com sucesso!")
else:
    print("Resposta:", data.decode())
