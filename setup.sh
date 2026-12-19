pkg update -y && pkg upgrade -y

pkg install git python curl cloudflared -y



#start the server
bash <(curl -fsSL https://raw.githubusercontent.com/kumarmanne1996/flask-cloudflare-health/main/run.sh)
