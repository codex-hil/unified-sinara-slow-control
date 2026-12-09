`timescale 1ns/1ps
module fabric_v2_tb;
reg sys_clk=0,sys_rst=1;
always #5 sys_clk=~sys_clk;
reg [21:0] bus_adr=0;
reg [31:0] bus_dat_w=0;
wire [31:0] bus_dat_r;
reg [3:0] bus_sel=15;
reg bus_cyc=0,bus_stb=0,bus_we=0;
wire bus_ack,bus_err;
reg [15:0] slot1_input=0;
wire [15:0] slot1_output,slot1_oe;
wire quiescent;
fabric_v2_core dut(.sys_clk(sys_clk),.sys_rst(sys_rst),
 .bus_adr(bus_adr),.bus_dat_w(bus_dat_w),.bus_dat_r(bus_dat_r),.bus_sel(bus_sel),
 .bus_cyc(bus_cyc),.bus_stb(bus_stb),.bus_we(bus_we),.bus_ack(bus_ack),.bus_err(bus_err),
 .slot1_input(slot1_input),.slot2_input(16'b0),.slot3_input(16'b0),.slot4_input(16'b0),
 .slot5_input(16'b0),.slot6_input(16'b0),.slot7_input(16'b0),.slot8_input(16'b0),
 .slot1_output(slot1_output),.slot1_oe(slot1_oe),.trigger_external(1'b0),
 .pad_ready(1'b1),.quiescent(quiescent));
reg [31:0] result;
task access;
 input integer address;
 input integer writing;
 input [31:0] value;
 input integer expect_error;
 begin
  @(negedge sys_clk);bus_adr=address/4;bus_we=writing;bus_dat_w=value;bus_cyc=1;bus_stb=1;
  #1;
  if(bus_err!==expect_error || bus_ack!==!expect_error)
    $fatal(1,"WB response addr %h err %b ack %b expected err %b",address,bus_err,bus_ack,expect_error);
  result=bus_dat_r;
  @(posedge sys_clk);#1;
  if(bus_ack || bus_err)$fatal(1,"held STB repeated");
  @(negedge sys_clk);bus_cyc=0;bus_stb=0;
 end
endtask
task wr;input integer a;input [31:0] v;begin access(a,1,v,0);end endtask
task rd;input integer a;begin access(a,0,0,0);end endtask
integer m,r,k,base_line,phase,polarity;
integer sampled=0;
reg [7:0] observed=0;
reg trace=0,previous_clk=0;
reg [7:0] slave_byte=0;
always @(posedge sys_clk) begin
 #2;
 if(trace)begin
  if(!slot1_output[base_line+3] && slot1_output[base_line]!=previous_clk)begin
   if((slot1_output[base_line]!=polarity)!=phase)begin
    observed={observed[6:0],slot1_output[base_line+1]};sampled=sampled+1;
   end else begin
    // Peripheral changes MISO on launch edges, stable across sample edges.
    slot1_input[base_line+2]=slave_byte[7-(sampled%8)];
   end
  end
  previous_clk=slot1_output[base_line];
 end
end
initial begin
 repeat(3)@(posedge sys_clk);
 @(negedge sys_clk);sys_rst=0;
 rd(0);if(result!==32'h53434636)$fatal(1,"magic");
 for(m=0;m<4;m=m+1)begin
  for(r=0;r<2;r=r+1)begin
   wr('h100,1);
   wr('h114,'h1004|((m>>1)<<8)|((m&1)<<9));
   wr('h128,r==0?'h4321:'h43210000);
   wr('h12c,0);wr('h144,10000);wr('h130,1);
   base_line=r*4;phase=m&1;polarity=m>>1;
   slave_byte=r==0?8'h69:8'h96;
   slot1_input=0;slot1_input[base_line+2]=slave_byte[7];
   sampled=0;observed=0;previous_clk=polarity;trace=1;
   wr('h100,2);wr('h108,'h305a0001);wr('h108,'ha5);
   wr('h100,3);
   access('h128,1,0,1);access('h130,1,1,1);
   // Wait for external result, then complete owner drain.
   k=0;rd('h104);
   while(!(result&2) && k<1000)begin rd('h104);k=k+1;end
   if(k==1000)$fatal(1,"transfer timeout");
   rd('h10c);
   if(result!==(r==0?32'h15a69:32'h15a96))$fatal(1,"RX route/mode %d/%d value %h",r,m,result);
   repeat(10)@(posedge sys_clk);
   trace=0;
   if(sampled!=8 || observed!==8'ha5)$fatal(1,"MOSI mode %d route %d edges %d value %h",m,r,sampled,observed);
   rd('h148);if(result!==(r==0?32'h4321:32'h43210000))$fatal(1,"route changed on rejected commit");
  end
 end
 // Session rejection while external FIFO is already empty.
 wr('h100,2);wr('h108,'h70000000);repeat(50)@(posedge sys_clk);
 wr('h100,3);rd('h104);if(!(result&8))$fatal(1,"CS session missing");
 access('h128,1,0,1);access('h130,1,1,1);
 access('h108,1,'h80000000,1);
 wr('h100,2);wr('h108,'h80000000);repeat(50)@(posedge sys_clk);
 wr('h100,1);
 // Static queue occupation also rejects route shadow writes.
 wr('h100,0);wr('h108,'h10000001);wr('h100,1);
 access('h128,1,0,1);wr('h134,1);
 wr('h144,100);wr('h130,1);wr('h100,2);wr('h108,'h70000000);
 repeat(160)@(posedge sys_clk);rd('h104);
 if((result>>4)!==3)$fatal(1,"watchdog status %h",result);
 wr('h100,1);wr('h134,1);
 $display("SCF6 GENERATED RTL PASS ADC/PGIA modes0..3, MOSI/RX, queued/CS reject");$finish;
end
initial begin #5000000;$fatal(1,"test watchdog");end
endmodule
