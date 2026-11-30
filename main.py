# Alpha Links Bot complete main.py replacement
import os,json,time,re,sys,requests
from datetime import datetime,timezone
import video
TG=os.getenv('TELEGRAM_BOT_TOKEN','').strip()
CHAT=os.getenv('TELEGRAM_CHAT_ID','716191921').strip()
KEY=os.getenv('GEMINI_API_KEY','').strip()
HUB=os.getenv('LINK_HUB_URL','').strip()
MODE=os.getenv('FORCE_MODE','auto').strip().lower()
MODES=['news','funded','airdrop','market','referral']
STATE='state.json'
def log(x): print('[main] '+str(x),flush=True)
def sendmsg(t):
 if not TG:return False
 try:return requests.post(f'https://api.telegram.org/bot{TG}/sendMessage',data={'chat_id':CHAT,'text':t},timeout=30).ok
 except Exception as e:log(e);return False
def sendvideo(p,c):
 if not TG:raise RuntimeError('TELEGRAM_BOT_TOKEN missing')
 if not os.path.isfile(p):raise RuntimeError('MP4 missing')
 if os.path.getsize(p)>49*1024*1024:raise RuntimeError('MP4 exceeds Telegram upload size')
 with open(p,'rb') as f:
  r=requests.post(f'https://api.telegram.org/bot{TG}/sendVideo',data={'chat_id':CHAT,'caption':c[:1000]},files={'video':(os.path.basename(p),f,'video/mp4')},timeout=180)
 if not r.ok:raise RuntimeError(f'Telegram upload failed {r.status_code}: {r.text[:500]}')
def loadstate():
 try:
  with open(STATE,encoding='utf8') as f:return json.load(f)
 except:return {}
def savestate(s):
 with open(STATE,'w',encoding='utf8') as f:json.dump(s,f,ensure_ascii=False,indent=2)
def modepick():
 if MODE in MODES:return MODE
 return MODES[int(datetime.now(timezone.utc).timestamp()//10800)%len(MODES)]
def research(m):
 if m=='market':
  try:
   d=requests.get('https://api.coingecko.com/api/v3/simple/price',params={'ids':'bitcoin,ethereum,solana','vs_currencies':'usd','include_24hr_change':'true'},timeout=20);d.raise_for_status()
   return 'Live market data: '+json.dumps(d.json())
  except Exception as e:return 'Market data unavailable. Avoid fabricating price data. '+str(e)
 if m=='news':return 'Create a news-literacy or crypto current-events explainer. Do not fabricate recent news.'
 if m=='funded':return 'Educate viewers how to check free funded trading offers, rules, scam signs; do not invent active offers.'
 if m=='airdrop':return 'Airdrop/reward safety education: wallet drainer risks, never share seed phrases, verify official source. No fabricated offers.'
 return 'Referral/affiliate education: disclosure, realistic expectations, no guaranteed income.'
def plan(m,ctx):
 if not KEY:raise RuntimeError('GEMINI_API_KEY missing')
 from google import genai
 c=genai.Client(api_key=KEY)
 prompt=('Create a 60-75 second faceless crypto/trading educational Short in Hinglish. Mode: '+m+'. Context: '+ctx+
 '\nReturn ONLY JSON keys video_title,description,hashtags,scenes. 6-7 scenes; fields label,title,stat,stat_label,caption,speech,emphasis,photo_queries. Captions Roman Hinglish; speech natural Hindi. Short sentences. No invented data/offers, no income promises, no financial advice. Include safety note. Photo queries two English descriptions without logos/faces.')
 last=None
 for model in [os.getenv('GEMINI_MODEL','gemini-flash-latest'),'gemini-2.5-flash','gemini-2.0-flash']:
  for attempt in range(2):
   try:
    r=c.models.generate_content(model=model,contents=prompt,config={'response_mime_type':'application/json'})
    raw=re.sub(r'^```(?:json)?|```$','',(r.text or '').strip(),flags=re.M).strip();d=json.loads(raw);ss=[]
    for x in d.get('scenes',[]):
     if x.get('speech') or x.get('caption'):
      ss.append({k:x.get(k,'') for k in ['label','title','stat','stat_label','caption','speech']}|{'emphasis':(x.get('emphasis') or [])[:3],'photo_queries':(x.get('photo_queries') or [])[:3]})
    if len(ss)<4:raise ValueError('Too few scenes')
    d['scenes']=ss[:8];return d
   except Exception as e:last=e;log(f'{model} retry {attempt+1}: {e}');time.sleep(4*(attempt+1))
 raise RuntimeError('Script generation failed: '+str(last))
def main():
 s=loadstate();m=modepick();log('Mode: '+m);d=plan(m,research(m));os.makedirs('output',exist_ok=True);p='output/short.mp4'
 if os.path.exists(p):os.remove(p)
 dur=video.make_video(d['scenes'],p);video.validate_video(p)
 title=(d.get('video_title') or 'Crypto Short')[:70]
 sendvideo(p,f'🎬 {title}\n{int(dur)} sec\nBuffer pe schedule karo')
 msg='📌 YouTube metadata\n\nTitle: '+title+'\n\n'+str(d.get('description',''))+'\n'+' '.join(d.get('hashtags') or [])+'\n\nRisk disclaimer: financial advice nahi.'
 if HUB:msg+='\n\nLink: '+HUB
 sendmsg(msg);s['last_success']=datetime.now(timezone.utc).isoformat();s['last_mode']=m;s['last_title']=title;s.setdefault('history',[]).append(title);s['history']=s['history'][-100:];savestate(s);log('Success: generated, validated and delivered.')
if __name__=='__main__':
 try:main()
 except Exception as e:
  log('FATAL: '+str(e));sendmsg('⚠️ Bot run failed: '+str(e)[:700]);sys.exit(1)
