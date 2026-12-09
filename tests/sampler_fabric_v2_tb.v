`timescale 1ns/1ps
// Logical EEM functions from the existing sampler_core driver, not FPGA pins:
// 0 ADC_CLK,1 ADC_MISO,2 SDR,3 CNV,4 PGIA_CLK,5 PGIA_MOSI,6 PGIA_MISO,7 LATCH.
module sampler_fabric_v2_tb;
reg sys_clk=0,sys_rst=1;
always #5 sys_clk=~sys_clk;
reg [21:0] bus_adr=0;
reg [31:0] bus_dat_w=0;
wire [31:0] bus_dat_r;
reg bus_cyc=0,bus_stb=0,bus_we=0;
wire bus_ack,bus_err;
reg [15:0] slot1_input=0;
wire [15:0] slot1_output,slot1_oe;
fabric_v2_core dut(.sys_clk(sys_clk),.sys_rst(sys_rst),
 .bus_adr(bus_adr),.bus_dat_w(bus_dat_w),.bus_dat_r(bus_dat_r),.bus_sel(4'hf),
 .bus_cyc(bus_cyc),.bus_stb(bus_stb),.bus_we(bus_we),.bus_ack(bus_ack),.bus_err(bus_err),
 .slot1_input(slot1_input),.slot2_input(16'b0),.slot3_input(16'b0),.slot4_input(16'b0),
 .slot5_input(16'b0),.slot6_input(16'b0),.slot7_input(16'b0),.slot8_input(16'b0),
 .slot1_output(slot1_output),.slot1_oe(slot1_oe),.trigger_external(1'b0),.pad_ready(1'b1));
reg [31:0] result;
task access;
 input integer address,writing;
 input [31:0] value;
 input integer expect_error;
 begin
  @(negedge sys_clk);bus_adr=address/4;bus_we=writing;bus_dat_w=value;bus_cyc=1;bus_stb=1;
  #1;
  if(bus_err!==expect_error || bus_ack!==!expect_error)
    $fatal(1,"WB response %h err %b ack %b expected err %b",address,bus_err,bus_ack,expect_error);
  result=bus_dat_r;
  @(posedge sys_clk);#1;
  if(bus_ack||bus_err)$fatal(1,"held STB repeated");
  @(negedge sys_clk);bus_cyc=0;bus_stb=0;
 end
endtask
task wr;input integer a;input [31:0] v;begin access(a,1,v,0);end endtask
task rd;input integer a;begin access(a,0,0,0);end endtask
task drain;
 integer tries,pending;
 begin
  tries=0;pending=1;
  while(pending && tries<5000)begin
   rd('h104);pending=(result&4)!=0;
   if(result&'hf0)$fatal(1,"slot fault %h",result);
   rd('h110);pending=pending || ((result&'hffff)!=0);tries=tries+1;
  end
  if(pending)$fatal(1,"drain timeout");
 end
endtask
task route;
 input integer adc;
 begin
  // Caller already blocked/drained; keep execute enabled to maintain idle OE.
  wr('h114,4); // no CS, selector0, mode0, divider4
  wr('h11c,adc?'hb4:'h0d);
  wr('h120,4);wr('h124,'hbd); // reviewed logical inactive levels: SDR1, clocks/latches0
  wr('h128,adc?'h00009031:'h90210000);wr('h12c,0);
  wr('h144,10000);wr('h130,1);
 end
endtask
localparam [127:0] ADC_FRAME=128'h8000ffff0000000112347fffa55a5aa5;
integer cycle=0,cnv_start=0,cnv_end=0,conversions=0,adc_samples=0,adc_total=0;
integer pgia_samples=0,latches=0,latch_start=0;
reg [15:0] pgia_shift=0,gains=0,previous=0;
reg monitoring=0;
always @(posedge sys_clk)begin
 #2;cycle=cycle+1;
 if(monitoring)begin
  if(slot1_output[3] && !previous[3])begin
   if(conversions!=0 && adc_samples!=128)$fatal(1,"incomplete ADC frame");
   conversions=conversions+1;adc_samples=0;cnv_start=cycle;slot1_input[1]=ADC_FRAME[127];
  end
  if(!slot1_output[3] && previous[3])begin
   if(cycle-cnv_start!=100)$fatal(1,"CNV width %d",cycle-cnv_start);
   cnv_end=cycle;
  end
  if(slot1_output[0] && !previous[0])begin
   if(conversions==0 || cycle-cnv_end<100)$fatal(1,"ADC conversion delay");
   adc_samples=adc_samples+1;adc_total=adc_total+1;
  end
  if(!slot1_output[0] && previous[0])
   slot1_input[1]=adc_samples<128?ADC_FRAME[127-adc_samples]:0;
  if(slot1_output[4] && !previous[4])begin
   pgia_shift={pgia_shift[14:0],slot1_output[5]};pgia_samples=pgia_samples+1;
  end
  if(slot1_output[7] && !previous[7])begin
   if(pgia_samples!=16)$fatal(1,"PGIA clocks %d",pgia_samples);
   gains=pgia_shift;latches=latches+1;latch_start=cycle;
  end
  if(!slot1_output[7] && previous[7])
   if(cycle-latch_start!=100)$fatal(1,"LATCH width");
 end
 previous=slot1_output;
end
integer n;
reg [7:0] expected;
task acquire;
 begin
  wr('h100,2);
  wr('h108,'h60000064); // CNV hardware pulse100 cycles
  wr('h108,'h40000064); // conversion delay100 cycles
  wr('h108,'h205a0010); // READ16 bytes, tag5a, no MOSI and no CS
  wr('h100,3);
  access('h128,1,'h93210000,1);access('h130,1,1,1);
  drain;
  for(n=0;n<16;n=n+1)begin
   rd('h10c);expected=ADC_FRAME>>(120-8*n);
   if(result!==((n==15?'h10000:0)|'h5a00|expected))$fatal(1,"ADC byte %d got %h expected %h",n,result,expected);
  end
  if(adc_samples!=128)$fatal(1,"ADC samples %d",adc_samples);
  if(slot1_oe!=='hbd)$fatal(1,"Sampler OE %h",slot1_oe);
 end
endtask
initial begin
 repeat(3)@(posedge sys_clk);@(negedge sys_clk);sys_rst=0;
 wr('h118,4);route(1);monitoring=1;
 acquire;
 // A read-only ADC route must reject WRITE before producing any clock.
 wr('h100,0);wr('h108,'h10000001);wr('h108,'h55);wr('h100,2);
 repeat(50)@(posedge sys_clk);wr('h100,3);rd('h104);
 if((result&'hf0)!=='h10 || adc_total!=128)$fatal(1,"missing MOSI accepted or generated clocks");
 wr('h100,1);wr('h134,1);wr('h100,3);
 route(0);wr('h100,2);
 wr('h108,'h10000002);wr('h108,'he41b); // write-only PGIA route, gain control word1be4
 wr('h108,'h60000064); // independent hardware LATCH after the shift
 wr('h100,3);access('h130,1,1,1);drain;
 if(gains!==16'h1be4 || latches!=1 || pgia_samples!=16)$fatal(1,"PGIA gain/latch %h %d %d",gains,latches,pgia_samples);
 route(1);acquire;
 if(conversions!=2 || adc_total!=256 || gains!==16'h1be4)$fatal(1,"route return corrupt");
 $display("SCF6 SAMPLER RTL PASS ADC128 -> PGIA16+LATCH -> ADC128; no CS, optional MOSI, busy reject, constant OE");$finish;
end
initial begin #5000000;$fatal(1,"bench watchdog");end
endmodule
