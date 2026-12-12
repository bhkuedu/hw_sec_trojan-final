module top (n0, n1, n2, n3, n4, n5, n6, n7, n8, n9, n10, n11, n12);
    input n0, n1, n2, n3;
    input [1:0] n4, n5;
    output n6, n7;
    output [6:0] n8, n9;
    output [3:0] n10, n11, n12;
    wire n0, n1, n2, n3;
    wire [1:0] n4, n5;
    wire n6, n7;
    wire [6:0] n8, n9;
    wire [3:0] n10, n11, n12;
    wire [2:0] n13;
    wire [15:0] n14;
    wire n15, n16, n17, n18, n19, n20, n21, n22;
    wire n23, n24, n25, n26, n27, n28, n29, n30;
    wire n31, n32, n33, n34, n35, n36, n37, n38;
    wire n39, n40, n41, n42, n43, n44, n45, n46;
    wire n47, n48, n49, n50, n51, n52, n53, n54;
    wire n55, n56, n57, n58, n59, n60, n61, n62;
    wire n63, n64, n65, n66;
    wire n67, n68, n69, n70, n71, n72, n73, n74, n75, n76, n77, n78, n79, n80, n81, n82, n83, n84, n85, n86, n87, n88, n89, n90, n91, n92, n93, n94, n95, n96;
    not g83(n75, n4[1]);
    not g84(n76, n5[0]);
    not g85(n77, n4[0]);
    not g86(n78, n5[1]);
    not g87(n79, n3);
    not g88(n80, n13[0]);
    not g89(n81, n2);
    or g90(n32, n75, n81);
    not g91(n82, n32);
    or g92(n36, n79, n80);
    not g93(n37, n36);
    or g94(n39, n75, n36);
    not g95(n83, n39);
    or g96(n43, n32, n39);
    not g97(n84, n43);
    or g98(n48, n82, n83);
    not g99(n85, n48);
    or g100(n33, n77, n81);
    not g101(n86, n33);
    or g102(n40, n77, n36);
    not g103(n87, n40);
    or g104(n88, n3, n13[0]);
    not g105(n29, n88);
    xnor g106(n89, n3, n13[0]);
    not g107(n38, n89);
    or g108(n47, n75, n89);
    not g109(n90, n47);
    or g110(n52, n87, n90);
    not g111(n53, n52);
    or g112(n54, n33, n53);
    not g113(n91, n54);
    or g114(n57, n86, n52);
    not g115(n92, n57);
    or g116(n30, n78, n81);
    not g117(n31, n30);
    or g118(n41, n78, n36);
    not g119(n93, n41);
    or g120(n45, n77, n89);
    not g121(n94, n45);
    or g122(n50, n93, n94);
    not g123(n95, n50);
    or g124(n55, n30, n95);
    not g125(n56, n55);
    or g126(n96, n31, n50);
    not g127(n58, n96);
    or g128(n34, n76, n81);
    not g129(n35, n34);
    or g130(n42, n76, n36);
    not g131(n67, n42);
    or g132(n44, n78, n89);
    not g133(n68, n44);
    or g134(n51, n67, n68);
    not g135(n69, n51);
    or g136(n59, n34, n69);
    or g137(n60, n58, n59);
    not g138(n70, n60);
    or g139(n63, n56, n70);
    not g140(n71, n63);
    or g141(n64, n92, n71);
    not g142(n72, n64);
    or g143(n65, n91, n72);
    not g144(n73, n65);
    or g145(n66, n85, n73);
    not g146(n74, n66);
    or g147(n14[5], n84, n74);
    or g148(n49, n84, n85);
    xnor g149(n14[4], n65, n49);
    or g150(n62, n91, n92);
    xnor g151(n10[3], n63, n62);
    xnor g152(n61, n30, n50);
    xnor g153(n10[2], n59, n61);
    xnor g154(n10[1], n34, n51);
    or g155(n46, n76, n89);
    not g156(n10[0], n46);
    not g3(n11[0] ,n20);
    buf g8(n12[1], 1'b0);
    dff g9(.RN(1'b1), .SN(1'b1), .CK(n0), .D(n27), .Q(n13[0]));
    not g11(n25 ,n24);
    nor g13(n23 ,n22 ,n6);
    buf g14(n12[3], 1'b0);
    buf g17(n8[2], 1'b0);
    nor g18(n16 ,n10[3] ,n10[2]);
    not g19(n11[1] ,n21);
    buf g21(n8[3], n8[6]);
    nor g22(n27 ,n1 ,n26);
    buf g23(n8[5], n8[6]);
    buf g24(n11[3], 1'b0);
    buf g25(n8[0], n8[6]);
    not g26(n22 ,n13[0]);
    buf g28(n9[2], n8[6]);
    dff g29(.RN(1'b1), .SN(1'b1), .CK(n0), .D(n23), .Q(n6));
    buf g33(n9[6], 1'b0);
    nand g34(n21 ,n14[5] ,n19);
    nor g38(n15 ,n10[1] ,n10[0]);
    buf g40(n12[0], 1'b0);
    buf g41(n9[0], n8[6]);
    buf g46(n11[2], 1'b0);
    buf g47(n8[4], n8[6]);
    buf g48(n9[1], n8[6]);
    nor g50(n18 ,n10[3] ,n10[2]);
    dff g54(.RN(1'b1), .SN(1'b1), .CK(n0), .D(n13[0]), .Q(n8[6]));
    nand g59(n19 ,n18 ,n17);
    buf g61(n9[5], n8[6]);
    nand g62(n20 ,n14[4] ,n19);
    nor g63(n26 ,n13[0] ,n25);
    buf g64(n9[4], n8[6]);
    buf g65(n7, 1'b0);
    nand g71(n24 ,n2 ,n28);
    nor g73(n17 ,n10[1] ,n10[0]);
    buf g74(n8[1], 1'b0);
    buf g75(n9[3], 1'b0);
    nand g79(n28 ,n16 ,n15);
    buf g82(n12[2], 1'b0);
endmodule

module dff (
    input CK,
    input D,
    input RN,
    input SN,
    output reg Q
);

always @(posedge CK or negedge RN or negedge SN) begin
    if (!RN)
        Q <= 1'b0;
    else if (!SN)
        Q <= 1'b1;
    else
        Q <= D;
end

endmodule