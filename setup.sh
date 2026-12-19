pkg update -y && pkg upgrade -y

pkg install git python curl cloudflared -y



#start the server
bash <(curl -fsSL https://raw.githubusercontent.com/kumarmanne1996/flask-cloudflare-health/main/run.sh)

#wake lock acquire command
termux-wake-lock

#Flask live logs
tail -f ~/flask-cloudflare-health/flask.log


#Cloudflare Tunnel live logs
tail -f ~/flask-cloudflare-health/cloudflare.log


#Monitor both logs simultaneously
tail -f ~/flask-cloudflare-health/flask.log ~/flask-cloudflare-health/cloudflare.log

