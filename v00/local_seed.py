"""Opt-in isolated probe seeds only. No business authentication or migration."""
import base64, getpass, hashlib, hmac, os, secrets, subprocess, sys

PROJECT='medicalvision-v00-probe'
CONTAINER='medicalvision-v00-probe-db-1'
USERS=(('admin','admin'),('testuser','user'))

def query(sql):
    command=['docker','exec','-i',CONTAINER,'sh','-c','PGPASSWORD="$(cat /run/secrets/probe_password)" psql -h 127.0.0.1 -U vision_probe -d vision_probe -X -qAt -v ON_ERROR_STOP=1']
    return subprocess.run(command,input=sql,text=True,capture_output=True,check=True).stdout.strip()

def make_hash(password):
    salt=secrets.token_bytes(16); derived=hashlib.scrypt(password.encode(),salt=salt,n=16384,r=8,p=1,dklen=32)
    return 'scrypt$16384$8$1$'+base64.b64encode(salt).decode()+'$'+base64.b64encode(derived).decode()

def verify(password,encoded):
    kind,n,r,p,salt,digest=encoded.split('$')
    if (kind,n,r,p)!=('scrypt','16384','8','1'): return False
    value=hashlib.scrypt(password.encode(),salt=base64.b64decode(salt),n=int(n),r=int(r),p=int(p),dklen=32)
    return hmac.compare_digest(value,base64.b64decode(digest))

def main():
    if os.environ.get('VISION_V00_LOCAL_SEED')!='1' or sys.argv[1:] not in (['seed'],['check']): raise SystemExit('Explicit local seed mode required')
    context=subprocess.check_output(['docker','context','show'],text=True).strip()
    label=subprocess.check_output(['docker','inspect','--format','{{ index .Config.Labels "com.docker.compose.project" }}',CONTAINER],text=True).strip()
    if context!='desktop-linux' or label!=PROJECT: raise SystemExit('Unexpected local probe target')
    passwords={u:getpass.getpass('Local '+u+' password: ') for u,_ in USERS}
    if any(not v for v in passwords.values()): raise SystemExit('Empty password rejected')
    if sys.argv[1]=='seed':
        values=','.join("('%s','%s','%s')"%(u,r,make_hash(passwords[u])) for u,r in USERS)
        query("BEGIN; SELECT pg_advisory_xact_lock(20461113); CREATE TABLE IF NOT EXISTS v00_local_seeds(username text PRIMARY KEY, role_name text NOT NULL, password_hash text NOT NULL); DO $$ BEGIN IF EXISTS (SELECT 1 FROM v00_local_seeds WHERE (username='admin' AND role_name<>'admin') OR (username='testuser' AND role_name<>'user')) THEN RAISE EXCEPTION 'seed role conflict'; END IF; END $$; INSERT INTO v00_local_seeds(username,role_name,password_hash) VALUES "+values+" ON CONFLICT(username) DO NOTHING; COMMIT;")
        print('local seeds committed without overwriting existing rows')
    else:
        rows=query("SELECT username || '|' || role_name || '|' || password_hash FROM v00_local_seeds WHERE username IN ('admin','testuser') ORDER BY username;").splitlines()
        parsed={}
        for line in rows:
            u,r,h=line.split('|');parsed[u]=(r,h)
        if set(parsed)!=set(passwords): raise SystemExit('Missing seed')
        for u,r in USERS:
            role,stored=parsed[u]
            if role!=r or not verify(passwords[u],stored) or verify(passwords[u]+'-wrong',stored) or stored==passwords[u]: raise SystemExit('Verification failed')
        print('roles and correct/incorrect passwords verified; no plaintext stored')
if __name__=='__main__': main()
