"""Record real child-process resource usage, including failed attempts."""
import datetime,json,resource,subprocess,sys,time
from pathlib import Path
start=datetime.datetime.now(datetime.timezone.utc).isoformat();t=time.monotonic()
result=subprocess.run(sys.argv[1:]);r=resource.getrusage(resource.RUSAGE_CHILDREN)
Path('job-metrics.json').write_text(json.dumps(dict(start=start,end=datetime.datetime.now(datetime.timezone.utc).isoformat(),
 wall_seconds=time.monotonic()-t,cpu_hours=(r.ru_utime+r.ru_stime)/3600,peak_ram_kib=r.ru_maxrss,
 exit_code=result.returncode,command=sys.argv[1:],activity_description='SCF6 RTL validation',activity_category='research'),indent=2)+'\n')
sys.exit(result.returncode)
