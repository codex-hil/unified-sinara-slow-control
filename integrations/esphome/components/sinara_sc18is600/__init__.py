"""Explicit SC18IS600 SPI-I2C bridge, never an identity probe."""
import esphome.codegen as cg
import esphome.config_validation as cv
import esphome.final_validate as fv
from esphome.components import spi, i2c
from esphome.const import CONF_ID
DEPENDENCIES = ["spi"]
AUTO_LOAD = ["i2c"]
MULTI_CONF = True
ns = cg.esphome_ns.namespace("sinara_sc18is600")
BridgeBus = ns.class_("BridgeBus", cg.Component, i2c.I2CBus, spi.SPIDevice)

def validate(c):
    if c['data_rate'] > 1200000 or str(c['spi_mode']).split('::')[-1] != 'MODE3':
        raise cv.Invalid('SC18IS600 requires mode3 and SPI <=1.2MHz')
    return c
CONFIG_SCHEMA = cv.All(cv.Schema({
    cv.GenerateID():cv.declare_id(BridgeBus),
    cv.Optional('timeout_ms',default=100):cv.int_range(min=1,max=1000),
}).extend(cv.COMPONENT_SCHEMA).extend(spi.spi_device_schema(cs_pin_required=False,default_data_rate='1MHz',default_mode='MODE3')),validate)

def final_validate(c):
    full=fv.full_config.get()
    buses=full.get('spi',[])
    if isinstance(buses,dict):buses=[buses]
    bus=next(b for b in buses if b[CONF_ID]==c['spi_id'])
    if 'fpga_id' not in bus:raise cv.Invalid('SC18IS600 requires the shared fabric hardware SPI backend')
    roots=full['sinara_fpga']
    if isinstance(roots,dict):roots=[roots]
    root=next(r for r in roots if r[CONF_ID]==bus['fpga_id'])
    module=next((m for m in root['modules'] if m['slot']==bus['slot']),None)
    if module is None or module['type']!='sc18is600':raise cv.Invalid('declare sc18is600 module/identity in the bus slot')
    if root['_profile']['slots'][bus['slot']-1]['route']['mode'] not in ('direct','parallel'):
        raise cv.Invalid('SC18IS600 requires active-low hardware CS')
    return c
FINAL_VALIDATE_SCHEMA=final_validate
async def to_code(c):
    var=cg.new_Pvariable(c[CONF_ID])
    await cg.register_component(var,c)
    await spi.register_spi_device(var,c)
    cg.add(var.set_timeout_ms(c['timeout_ms']))
