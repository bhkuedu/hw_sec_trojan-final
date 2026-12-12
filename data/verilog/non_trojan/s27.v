// ISCAS89 s27 structural gate-level netlist
module s27(CK, G0, G1, G2, G3, G17);
    input CK, G0, G1, G2, G3;
    output G17;
    wire G5, G6, G7, G8, G9, G10, G11, G12, G13, G14, G15, G16;

    dff DFF_0(G5, G10, CK);
    dff DFF_1(G6, G11, CK);
    dff DFF_2(G7, G13, CK);

    not INV_0(G14, G0);
    not INV_1(G17, G11);

    and AND2_0(G8, G14, G6);

    or  OR2_0(G15, G12, G8);
    or  OR2_1(G16, G3, G8);

    nand NAND2_0(G9, G16, G15);

    nor NOR2_0(G10, G14, G11);
    nor NOR2_1(G11, G5, G9);
    nor NOR2_2(G12, G1, G7);
    nor NOR2_3(G13, G2, G12);
endmodule
