from __future__ import annotations

from typing import Any, Dict, List


def get_builtin_universes() -> List[Dict[str, Any]]:
    return [
        {
            "name": "mandelbrot-semantic-atlas",
            "version": 1,
            "axioms": [
                "domain(spatial, C_plane)",
                "metric(spatial, euclidean)",
                "domain(knowledge, unit_hypersphere_8d)",
                "entity(sensor_eo)",
                "entity(sensor_sar)",
                "capabilities(sensor_eo, optical)",
                "capabilities(sensor_sar, all_weather)",
                "obligatory(verify_cid)",
                "permitted(synthesize_on_demand)",
                "forbidden(store_raw_bitmap_bloat)",
            ],
            "invariants": {
                "required_derived_predicates": ["fusion_ready", "governed_node"],
                "symbolic": [
                    {
                        "name": "euclidean_rotation_norm",
                        "variables": ["x", "y", "theta"],
                        "invariant_expr": "x**2 + y**2",
                        "transform_map": {
                            "x": "cos(theta)*x - sin(theta)*y",
                            "y": "sin(theta)*x + cos(theta)*y",
                        },
                    }
                ],
            },
            "generative_principles": [
                {
                    "name": "mandelbrot_escape_kernel",
                    "type": "complex_dynamical",
                    "family": "mandelbrot",
                    "power": 2,
                    "escape_radius": 2.0,
                },
                {
                    "name": "geoint_semantic_manifold",
                    "type": "semantic_recursion",
                    "dim": 8,
                    "branch_factor": 3,
                    "contraction_alpha": 0.6180339887,
                    "relation_type": "refines_scale",
                    "labels": ["electro_optical", "synthetic_aperture", "epistemic_fusion"],
                    "seed_vector": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                },
            ],
            "inference_rules": [
                {
                    "name": "derive_fusion_ready",
                    "head": "fusion_ready(?A, ?B)",
                    "body": [
                        "capabilities(?A, optical)",
                        "capabilities(?B, all_weather)",
                        "not forbidden(?A)",
                    ],
                },
                {
                    "name": "derive_governed_node",
                    "head": "governed_node(?E)",
                    "body": [
                        "entity(?E)",
                        "obligatory(verify_cid)",
                        "not forbidden(?E)",
                    ],
                },
            ],
        },
        {
            "name": "sierpinski-contractive-ifs",
            "version": 1,
            "axioms": [
                "domain(geometry, R2)",
                "metric(geometry, banach_contraction)",
                "obligatory(preserve_self_similarity)",
                "seed_state(sierpinski_gasket)",
            ],
            "invariants": {
                "required_derived_predicates": ["attractor_unique"],
                "symbolic": [
                    {
                        "name": "scaling_ratio_identity",
                        "variables": ["r"],
                        "invariant_expr": "3 * (r**2) - Rational(3, 4)",
                        "transform_map": {"r": "r"},
                        "assumptions": ["r - Rational(1, 2)"],
                    }
                ],
            },
            "generative_principles": [
                {
                    "name": "sierpinski_three_maps",
                    "type": "ifs_attractor",
                    "operators": [
                        {"matrix": [[0.5, 0.0], [0.0, 0.5]], "offset": [0.0, 0.0], "p": 0.3333333333},
                        {"matrix": [[0.5, 0.0], [0.0, 0.5]], "offset": [0.5, 0.0], "p": 0.3333333333},
                        {"matrix": [[0.5, 0.0], [0.0, 0.5]], "offset": [0.25, 0.4330127019], "p": 0.3333333334},
                    ],
                }
            ],
            "inference_rules": [
                {
                    "name": "banach_attractor_existence",
                    "head": "attractor_unique(?S)",
                    "body": [
                        "seed_state(?S)",
                        "metric(geometry, banach_contraction)",
                    ],
                }
            ],
        },
        {
            "name": "barnsley-botanical-ifs",
            "version": 1,
            "axioms": [
                "domain(botany, R2)",
                "seed_state(barnsley_fern)",
                "obligatory(contractive_bound)",
            ],
            "invariants": {
                "required_derived_predicates": ["attractor_unique"],
                "symbolic": [],
            },
            "generative_principles": [
                {
                    "name": "barnsley_four_maps",
                    "type": "ifs_attractor",
                    "operators": [
                        {"matrix": [[0.0, 0.0], [0.0, 0.16]], "offset": [0.0, 0.0], "p": 0.01},
                        {"matrix": [[0.85, 0.04], [-0.04, 0.85]], "offset": [0.0, 1.60], "p": 0.85},
                        {"matrix": [[0.20, -0.26], [0.23, 0.22]], "offset": [0.0, 1.60], "p": 0.07},
                        {"matrix": [[-0.15, 0.28], [0.26, 0.24]], "offset": [0.0, 0.44], "p": 0.07},
                    ],
                }
            ],
            "inference_rules": [
                {
                    "name": "fern_attractor_theorem",
                    "head": "attractor_unique(?S)",
                    "body": ["seed_state(?S)", "obligatory(contractive_bound)"],
                }
            ],
        },
    ]
