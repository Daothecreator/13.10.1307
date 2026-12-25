// Sovereign AI-HPC Orchestration Layer — Silicon-Level RLI/ALI Cross-Domain Guard
// Enforces MLS lattice dominance, STRAPSO co-signature, WORM receipt binding,
// and BDOA-SOIM v2.0 Delay-Insensitive Dual-Rail Muller C-Element synchronization.
// Target: Cadence JasperGold / Synopsys VC Formal FPV

module muller_c_element (
    input  logic a,
    input  logic b,
    input  logic rst_n,
    output logic y
);
    // Delay-insensitive state equation: Y+ = (A & B) | ((A | B) & Y)
    always_comb begin
        if (!rst_n)
            y = 1'b0;
        else
            y = (a & b) | ((a | b) & y);
    end
endmodule

module rli_ali_cds_guard (
    input  logic         clk,
    input  logic         rst_n,
    // Dual-rail biological (B) and digital (D) sync rails
    input  logic         db_t,
    input  logic         db_f,
    input  logic         dd_t,
    input  logic         dd_f,
    // Cross-domain request interface
    input  logic         req_valid,
    input  logic         s_dv,
    input  logic [31:0]  s_mask,
    input  logic [7:0]   s_tier,
    input  logic         t_dv,
    input  logic [31:0]  t_mask,
    input  logic [7:0]   t_tier,
    input  logic         strapso_cosigned,
    input  logic [255:0] payload_hash,
    input  logic         worm_committed,
    // Authorized HPC fabric bridge output (Slingshot-11 / Tofu-D)
    output logic         bridge_open,
    output logic         mls_allowed,
    output logic         sync_ack,
    output logic         fault_halt
);
    logic v_b, v_d, mutex_hazard;
    logic dv_dom, mask_sub, tier_dom, label_dom;

    // Dual-rail validity and forbidden (1,1) hazard detection
    assign v_b          = db_t ^ db_f;
    assign v_d          = dd_t ^ dd_f;
    assign mutex_hazard = (db_t & db_f) | (dd_t & dd_f);

    // Muller C-element completion synchronizer
    muller_c_element u_sync_c (
        .a     (v_b),
        .b     (v_d),
        .rst_n (rst_n),
        .y     (sync_ack)
    );

    // Combinational MLS dominance check
    assign dv_dom    = (!s_dv) | t_dv;
    assign mask_sub  = ((s_mask & t_mask) == s_mask);
    assign tier_dom  = (s_tier <= t_tier);
    assign label_dom = dv_dom & mask_sub & tier_dom;

    assign mls_allowed = strapso_cosigned | label_dom;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            bridge_open <= 1'b0;
            fault_halt  <= 1'b0;
        end else if (mutex_hazard) begin
            bridge_open <= 1'b0;
            fault_halt  <= 1'b1;
        end else if (req_valid && (payload_hash != 256'd0) && mls_allowed && worm_committed && sync_ack && !fault_halt) begin
            bridge_open <= 1'b1;
        end else begin
            bridge_open <= 1'b0;
        end
    end

    // =========================================================================
    // SystemVerilog Assertions (SVA) for Formal Property Verification (FPV)
    // =========================================================================
    `ifdef FORMAL
    // SVA-1: No forbidden dual-rail (1,1) state may ever open the HPC bridge
    property p_dual_rail_mutex_safety;
        @(posedge clk) disable iff (!rst_n)
        mutex_hazard |=> (!bridge_open && fault_halt);
    endproperty
    assert_dual_rail_mutex: assert property (p_dual_rail_mutex_safety);

    // SVA-2: Strict MLS Non-Interference — bridge_open implies dominance OR STRAPSO
    property p_mls_non_interference;
        @(posedge clk) disable iff (!rst_n)
        bridge_open |-> $past(label_dom || strapso_cosigned);
    endproperty
    assert_mls_non_interference: assert property (p_mls_non_interference);

    // SVA-3: Non-repudiable WORM Liability Gate — no dispatch without WORM commit & non-zero payload
    property p_worm_before_dispatch;
        @(posedge clk) disable iff (!rst_n)
        bridge_open |-> ($past(worm_committed) && ($past(payload_hash) != 256'd0));
    endproperty
    assert_worm_before_dispatch: assert property (p_worm_before_dispatch);

    // SVA-4: Handshake Synchronization — bridge requires C-element completion
    property p_sync_before_dispatch;
        @(posedge clk) disable iff (!rst_n)
        bridge_open |-> $past(sync_ack);
    endproperty
    assert_sync_before_dispatch: assert property (p_sync_before_dispatch);
    `endif
endmodule
