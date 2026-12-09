// Actual generated SCF6 core + STM directions + QSPI decoder. No physical pads.
`timescale 1ns/1ps
module tb;
 reg sys_clk=0,sys_rst=1,qspi_sck=0,qspi_cs_n=1;
 reg [3:0] qspi_dq_i=0;
 wire [3:0] qspi_dq_o,qspi_dq_oe;
 stm_v2_qspi dut(.sys_clk(sys_clk),.sys_rst(sys_rst),.qspi_sck(qspi_sck),
   .qspi_cs_n(qspi_cs_n),.qspi_dq_i(qspi_dq_i),.qspi_dq_o(qspi_dq_o),.qspi_dq_oe(qspi_dq_oe));
 always #5 sys_clk=~sys_clk;
 task wait8; begin repeat(8) @(posedge sys_clk); #1; end endtask
 task nibble(input [3:0] value,output [3:0] received);
  begin qspi_sck=0;qspi_dq_i=value;wait8();received=qspi_dq_o;qspi_sck=1;wait8();end
 endtask
 reg [3:0] ignored;
 task word(input [31:0] value);
  integer n;begin for(n=28;n>=0;n=n-4)nibble(value>>n,ignored);end
 endtask
 task begin_frame(input [7:0] opcode,input [23:0] address);
  begin qspi_cs_n=1;qspi_sck=0;wait8();qspi_cs_n=0;wait8();word({opcode,address});end
 endtask
 task end_frame;
  begin qspi_cs_n=1;wait8();if(qspi_dq_oe!==0)$fatal(1,"DQ OE held after CS");end
 endtask
 task write_reg(input [23:0] address,input [31:0] value);
  begin begin_frame(8'h32,address);word(value);end_frame();end
 endtask
 task read_check(input [23:0] address,input [31:0] expected);
  reg [31:0] value;reg [3:0] part;integer n;
  begin
   begin_frame(8'h0b,address);
   for(n=0;n<8;n=n+1)nibble(0,ignored);
   value=0;
   for(n=0;n<8;n=n+1)begin
    qspi_sck=0;qspi_dq_i=0;wait8();part=qspi_dq_o;
    if(qspi_dq_oe!==15)$fatal(1,"DQ OE missing during read");
    value=(value<<4)|part;qspi_sck=1;wait8();
   end
   end_frame();
   if(value!==expected)$fatal(1,"read %h: got %h expected %h",address,value,expected);
  end
 endtask
 initial begin
  repeat(10) @(posedge sys_clk);#1;sys_rst=0;
  read_check(24'h2c,16);
  read_check(24'hf08,32'h53544d32);
  read_check(24'hf0c,100000000);
  read_check(24'hf00,0);
  write_reg(24'h108,32'hdeadbeef); // blocked TX push -> Wishbone ERR
  read_check(24'hf00,2);
  write_reg(24'hf04,1);read_check(24'hf00,0);
  read_check(0,32'h53434636);read_check(4,32'h20000);read_check(8,32'h10083f);
  write_reg(24'h114,32'h1004);write_reg(24'h11c,32'h100);
  write_reg(24'h128,32'h4321);write_reg(24'h12c,0);write_reg(24'h130,1);
  write_reg(24'h30,1);read_check(24'hf00,0);
  read_check(24'h34,6);read_check(24'h38,1);
  write_reg(24'h100,0);write_reg(24'h30,1);read_check(24'hf00,2);
  $display("STM_V2_QSPI_PASS");$finish;
 end
 initial begin #2000000;$fatal(1,"simulation deadline");end
endmodule
