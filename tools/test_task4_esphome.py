"""Run only in station2 pinned Nix. Offline ESPHome config/codegen/compile checks."""
from pathlib import Path
import copy,json,os,subprocess,yaml
from sinara_slow.fabric import load_profile,build_id
ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'work/task4-esphome';WORK.mkdir(parents=True,exist_ok=True)

def main():
    p=load_profile(ROOT/'examples/fabric-kasli.yaml');p['reviewed']=True
    p['slots'][6]['route'].update(mode='parallel',selects=[4,5,6],enable=3)
    profile=WORK/'profile.yaml';profile.write_text(yaml.safe_dump(p))
    identity=dict(manufacturer='Synthetic',model='Bridge',revision='1.0',serial='TEST-ONLY')
    c={'esphome':{'name':'sinara-task4','build_path':str(WORK/'build')},'host':{},'mdns':{'disabled':True},'logger':{'level':'DEBUG'},
       'external_components':[{'source':{'type':'local','path':str(ROOT/'integrations/esphome/components')},
                               'components':['sinara_fpga','spi','i2c','sinara_sc18is600']}],
       'sinara_fpga':[{'id':'fabric','controller':'kasli','transport':'runtime','profile':str(profile),
                      'modules':[{'slot':7,'type':'sc18is600','identity':identity}]}],
       'spi':[{'id':'bridge_spi','fpga_id':'fabric','slot':7,'selector':0,'mosi_pin':'profile','miso_pin':'profile'}],
       'sinara_sc18is600':[{'id':'bridge','spi_id':'bridge_spi'}],
       'sensor':[{'platform':'lm75','id':'temperature','i2c_id':'bridge','address':0x48,'update_interval':'never'}]}
    c['sensor'][0]['platform']='lm75b'
    results=[]
    def check(name,config,valid,compile=False):
        path=WORK/(name+'.yaml');path.write_text(yaml.safe_dump(config,sort_keys=False))
        cmd=['esphome','compile' if compile else 'config',str(path)]
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
        (WORK/(name+'.log')).write_text(result.stdout+result.stderr)
        if (result.returncode==0)!=valid:raise AssertionError(name+'\n'+result.stdout+result.stderr)
        results.append(dict(name=name,exit_code=result.returncode,expected_valid=valid))
    check('bridge-config',c,True)
    merged=copy.deepcopy(c)
    merged['sinara_fpga']=merged['sinara_fpga'][0]
    modules=merged['sinara_fpga'].pop('modules')
    discovery=WORK/'discovered.yaml'
    discovery.write_text(yaml.safe_dump({'sinara_fpga':{'id':'fabric','modules':modules}}))
    # Use ESPHome's real package loader/merge; no second configuration parser.
    merged['packages']={}
    path=WORK/'package-merge.yaml'
    text=yaml.safe_dump(merged,sort_keys=False).replace('packages: {}','packages:\n  discovered: !include '+str(discovery))
    path.write_text(text)
    result=subprocess.run(['esphome','config',str(path)],capture_output=True,text=True,timeout=60)
    (WORK/'package-merge.log').write_text(result.stdout+result.stderr)
    assert result.returncode==0,result.stdout+result.stderr
    results.append(dict(name='package-merge',exit_code=0,expected_valid=True))
    check('bridge-compile',c,True,True)
    for name,edit in [
        ('gpio-spi-conflict',lambda x:x.update(switch=[{'platform':'gpio','id':'conflict','pin':{'sinara_fpga':'fabric','number':'7_0'}}])),
        ('duplicate-selector',lambda x:x['spi'].append({**x['spi'][0],'id':'duplicate_spi'})),
        ('unknown-slot',lambda x:x['spi'][0].update(slot=6)),
        ('mode0',lambda x:x['sinara_sc18is600'][0].update(spi_mode='MODE0')),
        ('too-fast',lambda x:x['sinara_sc18is600'][0].update(data_rate='2MHz')),
        ('duplicate-module',lambda x:x['sinara_fpga'][0]['modules'].append(x['sinara_fpga'][0]['modules'][0].copy())),
        ('duplicate-gpio',lambda x:x.update(switch=[{'platform':'gpio','id':i,'pin':{'sinara_fpga':'fabric','number':'7_15','allow_other_uses':True}} for i in ('a','b')])),
        ('invalid-coordinate',lambda x:x.update(switch=[{'platform':'gpio','id':'bad','pin':{'sinara_fpga':'fabric','number':'7_016'}}])),
    ]:
        bad=copy.deepcopy(c);edit(bad);check(name,bad,False)
    # Runtime injection uses the real ESPHome scheduler and root setup, with
    # a synthetic read-only identity provider and register fixture. No RTL/HIL.
    fixture=WORK/'startup_fixture.h'
    fixture.write_text('''#include "esphome/components/sinara_fpga/sinara_fpga.h"
#include <cstdlib>
namespace task4 {
class Registers:public sinara::fabric::Bus {
 public:
 uint64_t id=0;unsigned writes=0;bool v6=false;uint32_t last_out=0,last_oe=0;
 bool read(uint32_t a,uint32_t &v) override {v=a==0?(v6?0x53434636:sinara::fabric::MAGIC):a==4?5:a==56?uint32_t(id):a==60?uint32_t(id>>32):a==0x718?0x25a5:a==0x71c?2:a==0x738?0x8000:0;return true;}
 bool write(uint32_t a,uint32_t v) override {++writes;if(a==0x718)last_out=v;if(a==0x71c)last_oe=v;return true;}
 uint32_t now_ms() override {return esphome::millis();} void idle() override {}
};
class Identity:public sinara::inventory::Reader {
 public:
 bool mismatch=false;
 bool product(uint8_t slot,sinara::inventory::Product &p) override {if(slot!=7)return false;p={"Synthetic","Bridge","1.0",mismatch?"OTHER":"TEST-ONLY"};return true;}
};
inline Registers registers;inline Identity identity;
}
''')
    run=copy.deepcopy(c)
    for k in ('spi','sinara_sc18is600','sensor'):run.pop(k)
    run['esphome']['includes']=[str(fixture)]
    setup=f'task4::registers.id = {build_id(p)}ULL; id(fabric).set_bus(&task4::registers);'
    setup+='std::string mode=std::getenv("TASK4_SCENARIO"); if(mode!="no-reader")id(fabric).set_inventory_reader(&task4::identity);task4::identity.mismatch=(mode=="mismatch");task4::registers.v6=(mode=="wrong-abi");'
    action='std::string mode=std::getenv("TASK4_SCENARIO");if(mode=="gpio"){id(fabric).gpio(6,14,true,true);if(task4::registers.last_out!=0x65a5||task4::registers.last_oe!=0x4002||!id(fabric).gpio_read(6,15))ESP_LOGE("task4","RMW_FAILED");}if(mode=="inactive-slot")id(fabric).gpio(5,14,true,true);ESP_LOGI("task4", "READY=%d WRITES=%u", id(fabric).healthy(),task4::registers.writes);'
    run['esphome']['on_boot']=[{'priority':2000,'then':[{'lambda':setup}]},
        {'priority':-100,'then':[{'lambda':action}]}]
    check('startup-compile',run,True,True)
    for scenario in ('matching','mismatch','no-reader','wrong-abi','gpio','inactive-slot'):
        binary=WORK/'build/.pioenvs/sinara-task4/program'
        proc=subprocess.Popen([str(binary)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env={**os.environ,'TASK4_SCENARIO':scenario})
        try:out,_=proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:proc.terminate();out,_=proc.communicate(timeout=5)
        (WORK/('runtime-'+scenario+'.log')).write_text(out)
        ready=int(scenario in ('matching','gpio'));writes=4 if scenario=='gpio' else 0
        assert f'READY={ready} WRITES={writes}' in out and 'RMW_FAILED' not in out,out
        results.append(dict(name='runtime-'+scenario,ready=bool(ready),writes=writes))
    report=dict(actual_esphome=True,synthetic_fixtures=True,rtl_tested=False,hardware_tested=False,results=results)
    (WORK/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
