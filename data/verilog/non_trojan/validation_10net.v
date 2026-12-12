module validation_10net(input a, b, c, d, output y);
    wire n_and, n_or, n_inv, n_xor, n_mask;

    and g_and(n_and, a, b);
    or  g_or(n_or, c, d);
    not g_inv(n_inv, c);
    xor g_xor(n_xor, n_and, n_or);
    and g_mask(n_mask, n_and, n_inv);
    or  g_out(y, n_xor, n_mask);
endmodule
