FROM debian:bookworm-slim
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    xfce4 xfce4-terminal dbus-x11 xauth x11-xserver-utils \
    tigervnc-standalone-server novnc websockify \
    firefox-esr thunar fonts-dejavu ca-certificates procps \
 && apt-get clean && rm -rf /var/lib/apt/lists/*

# HF Spaces run as user 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user
WORKDIR /home/user

# Desktop session + startup script, written inline so no extra files are needed
RUN mkdir -p ~/.vnc \
 && printf '#!/bin/sh\nexec dbus-launch --exit-with-session startxfce4\n' > ~/.vnc/xstartup \
 && chmod +x ~/.vnc/xstartup \
 && printf '%s\n' \
    '#!/bin/bash' \
    'echo "${VNC_PASSWORD:-changeme}" | vncpasswd -f > ~/.vnc/passwd' \
    'chmod 600 ~/.vnc/passwd' \
    'vncserver :1 -geometry 1280x720 -depth 24 -localhost yes' \
    'exec websockify --web /usr/share/novnc 7860 localhost:5901' \
    > ~/start.sh \
 && chmod +x ~/start.sh

EXPOSE 7860
CMD ["/home/user/start.sh"]
