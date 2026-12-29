#!/usr/bin/env python3
"""Daily VPNGate residential subscription builder (runs in GitHub Actions).
Fetch public VPNGate list mirror -> ip-api batch -> keep residential ISP,
proxy=false nodes -> emit FlClash/mihomo OpenVPN subscription yaml."""
import base64, datetime, json, re, urllib.request

MIRROR = "https://cdn.jsdelivr.net/gh/GeorgeXie2333/vpngate-list-mirror@latest/data/servers.json"
BAD = ('softether','university','amazon','google','microsoft','oracle','hosting',
       'datacenter','vultr','linode','digitalocean','ovh','hetzner',
       'network information','cloud','server')
GOOD = ('korea telecom','sk broadband','lg uplus','kddi','dion','so-net','optage',
        'sony network','ntt','softbank','advanced wireless','ais','truebb',
        'viettel','fpt','charter','comcast','at&t','verizon','spectrum',
        'centurylink','orange','telstra','optus')

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'vpngate-sub/1.0'})
    return urllib.request.urlopen(req, timeout=60).read()

servers = json.loads(fetch(MIRROR))['servers']
body = json.dumps([{"query": s['ip'],
                    "fields": "status,countryCode,city,isp,org,proxy,hosting,query"}
                   for s in servers]).encode()
req = urllib.request.Request('http://ip-api.com/batch', data=body,
                             headers={'Content-Type': 'application/json'})
info = json.loads(urllib.request.urlopen(req, timeout=60).read())
for s, i in zip(servers, info):
    s['ipapi'] = i

cand = []
for s in servers:
    i = s['ipapi']
    isp = (i.get('isp') or '').lower(); org = (i.get('org') or '').lower()
    if i.get('status') != 'success' or i.get('proxy') or i.get('hosting'):
        continue
    if any(b in isp or b in org for b in BAD):
        continue
    if any(g in isp or g in org for g in GOOD):
        cand.append(s)
cand.sort(key=lambda x: -x['score'])
picked, per = [], {}
for s in cand:
    if per.get(s['country_code'], 0) >= 10:
        continue
    picked.append(s); per[s['country_code']] = per.get(s['country_code'], 0) + 1
    if len(picked) >= 30:
        break
if len(picked) < 5:
    raise SystemExit(f'too few residential nodes: {len(picked)}')

def block(cfg, tag):
    m = re.search(rf'<{tag}>\s*(.*?)\s*</{tag}>', cfg, re.S)
    return m.group(1).strip() if m else ''

def indent(text, n=8):
    return '\n'.join(' ' * n + line for line in text.splitlines())

names, proxies = [], []
for idx, s in enumerate(picked, 1):
    cfg = base64.b64decode(s['openvpn_config_base64']).decode(errors='ignore')
    remote = re.search(r'^remote\s+(\S+)\s+(\d+)', cfg, re.M)
    proto = (re.search(r'^proto\s+(\S+)', cfg, re.M) or [None, 'tcp'])[1]
    cipher = (re.search(r'^cipher\s+(\S+)', cfg, re.M) or [None, 'AES-128-CBC'])[1]
    auth = (re.search(r'^auth\s+(\S+)', cfg, re.M) or [None, 'SHA1'])[1]
    i = s['ipapi']
    name = re.sub(r'[^A-Za-z0-9\-]', '',
                  f"{s['country_code']}-{i.get('city','')}-{i.get('isp','').split()[0]}-{idx}")
    names.append(name)
    proxies.append(f"""  - name: "{name}"
    type: openvpn
    server: {remote.group(1)}
    port: {remote.group(2)}
    proto: {proto}
    cipher: {cipher}
    auth: {auth}
    udp: true
    handshake-timeout: 30
    username: vpn
    password: vpn
    tls-crypt: ""
    ca: |
{indent(block(cfg, 'ca'))}
    cert: |
{indent(block(cfg, 'cert'))}
    key: |
{indent(block(cfg, 'key'))}""")

now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
yaml = f"""# VPNGate volunteer residential exits - FlClash/mihomo subscription
# updated: {now}  nodes: {len(picked)} (auto-refreshed daily)
# WARNING: VPNGate logs connections; volunteers see unencrypted traffic.
# Borrow for browsing/Telegram only - never log into payment/sensitive accounts.
mixed-port: 7890
allow-lan: false
mode: rule
log-level: info
ipv6: false
dns:
  enable: true
  enhanced-mode: redir-host
  nameserver: [8.8.8.8, 1.1.1.1]
proxies:
{chr(10).join(proxies)}
proxy-groups:
  - name: 纯净家宽
    type: url-test
    proxies:
{chr(10).join('      - "' + n + '"' for n in names)}
    url: https://www.gstatic.com/generate_204
    interval: 300
    tolerance: 100
  - name: 4K视频
    type: url-test
    proxies:
{chr(10).join('      - "' + n + '"' for n in names)}
    url: https://www.gstatic.com/generate_204
    interval: 180
    tolerance: 50
  - name: 节点选择
    type: select
    proxies:
      - 纯净家宽
      - 4K视频
{chr(10).join('      - "' + n + '"' for n in names)}
rules:
  - DOMAIN-SUFFIX,youtube.com,4K视频
  - DOMAIN-SUFFIX,googlevideo.com,4K视频
  - DOMAIN-SUFFIX,ytimg.com,4K视频
  - DOMAIN-SUFFIX,netflix.com,4K视频
  - DOMAIN-SUFFIX,nflxvideo.net,4K视频
  - MATCH,节点选择
"""
open('sub.yaml', 'w').write(yaml)
print('nodes', len(picked), 'written sub.yaml')
