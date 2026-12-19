#1.install packages
pkg update -y && pkg upgrade -y

pkg install git python curl cloudflared -y



#2.start the server
bash <(curl -fsSL https://raw.githubusercontent.com/kumarmanne1996/flask-cloudflare-health/main/run.sh)

#3.wake lock acquire command
termux-wake-lock

#4.test server from cloudflare tunnel url showing in the logs,but logs will be hidden as process running in background

#5.Flask live logs
tail -f ~/flask-cloudflare-health/flask.log


#6.Cloudflare Tunnel live logs
tail -f ~/flask-cloudflare-health/cloudflare.log


#7.Monitor both logs simultaneously
tail -f ~/flask-cloudflare-health/flask.log ~/flask-cloudflare-health/cloudflare.log

