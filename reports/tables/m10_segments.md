# Segment rates

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.

```json
{
 "ieee": {
  "overall": {
   "alert_rate": 0.4590271427657549,
   "fpr_legit": 0.44000081873260194
  },
  "segments": {
   "ProductCD": {
    "values": {
     "C": {
      "n": 156,
      "alert_rate": 0.7838407937222924,
      "fpr_legit": 0.7419349970420273,
      "fpr_ratio_vs_overall": 1.6862127647378704
     },
     "H": {
      "n": 22,
      "alert_rate": 0.7922089074388522,
      "fpr_legit": 0.7777783553654137,
      "fpr_ratio_vs_overall": 1.7676747911646196
     },
     "R": {
      "n": 46,
      "alert_rate": 0.9201862097722788,
      "fpr_legit": 0.9166686160300047,
      "fpr_ratio_vs_overall": 2.0833338871287057
     },
     "S": {
      "n": 23,
      "alert_rate": 0.312018539578997,
      "fpr_legit": 0.24999853798604654,
      "fpr_ratio_vs_overall": 0.568177438183305
     },
     "W": {
      "n": 453,
      "alert_rate": 0.38267657845725844,
      "fpr_legit": 0.37195178657927425,
      "fpr_ratio_vs_overall": 0.8453433965206265
     }
    },
    "max_fpr_ratio": 2.0833338871287057,
    "min_fpr_ratio": 0.568177438183305
   },
   "DeviceType": {
    "values": {
     "desktop": {
      "n": 117,
      "alert_rate": 0.7760559617375938,
      "fpr_legit": 0.7560976723009634,
      "fpr_ratio_vs_overall": 1.7184006031599235
     },
     "mobile": {
      "n": 120,
      "alert_rate": 0.7775756035124807,
      "fpr_legit": 0.7407409974459118,
      "fpr_ratio_vs_overall": 1.6834991343415573
     }
    },
    "max_fpr_ratio": 1.7184006031599235,
    "min_fpr_ratio": 1.6834991343415573
   },
   "amount_bucket": {
    "values": {
     "Q1": {
      "n": 169,
      "alert_rate": 0.4719599801248095,
      "fpr_legit": 0.4430379746835443,
      "fpr_ratio_vs_overall": 1.0069026143171522
     },
     "Q2": {
      "n": 180,
      "alert_rate": 0.3689445404357813,
      "fpr_legit": 0.3534481054930517,
      "fpr_ratio_vs_overall": 0.8032896541218707
     },
     "Q3": {
      "n": 175,
      "alert_rate": 0.4482058568283804,
      "fpr_legit": 0.43478206035752354,
      "fpr_ratio_vs_overall": 0.9881392075812251
     },
     "Q4": {
      "n": 176,
      "alert_rate": 0.5750770162554163,
      "fpr_legit": 0.5555555555555556,
      "fpr_ratio_vs_overall": 1.2626239131913497
     }
    },
    "max_fpr_ratio": 1.2626239131913497,
    "min_fpr_ratio": 0.8032896541218707
   }
  },
  "note": "non-protected operational segments; no demographic attributes exist in either dataset"
 },
 "paysim_with_balances": {
  "overall": {
   "alert_rate": 1.0,
   "fpr_legit": 1.0
  },
  "segments": {
   "ProductCD": {
    "values": {},
    "max_fpr_ratio": null,
    "min_fpr_ratio": null
   },
   "DeviceType": {
    "values": {},
    "max_fpr_ratio": null,
    "min_fpr_ratio": null
   },
   "amount_bucket": {
    "values": {
     "Q1": {
      "n": 175,
      "alert_rate": 1.0,
      "fpr_legit": 1.0,
      "fpr_ratio_vs_overall": 1.0
     },
     "Q2": {
      "n": 175,
      "alert_rate": 1.0,
      "fpr_legit": 1.0,
      "fpr_ratio_vs_overall": 1.0
     },
     "Q3": {
      "n": 174,
      "alert_rate": 1.0,
      "fpr_legit": 1.0,
      "fpr_ratio_vs_overall": 1.0
     },
     "Q4": {
      "n": 176,
      "alert_rate": 1.0,
      "fpr_legit": 1.0,
      "fpr_ratio_vs_overall": 1.0
     }
    },
    "max_fpr_ratio": 1.0,
    "min_fpr_ratio": 1.0
   }
  },
  "note": "non-protected operational segments; no demographic attributes exist in either dataset"
 },
 "paysim_without_balances": {
  "overall": {
   "alert_rate": 0.6512585064619816,
   "fpr_legit": 0.6499998003643875
  },
  "segments": {
   "ProductCD": {
    "values": {},
    "max_fpr_ratio": null,
    "min_fpr_ratio": null
   },
   "DeviceType": {
    "values": {},
    "max_fpr_ratio": null,
    "min_fpr_ratio": null
   },
   "amount_bucket": {
    "values": {
     "Q1": {
      "n": 175,
      "alert_rate": 0.12788151290997193,
      "fpr_legit": 0.1275167291138072,
      "fpr_ratio_vs_overall": 0.19617964350500075
     },
     "Q2": {
      "n": 175,
      "alert_rate": 0.9146715151073418,
      "fpr_legit": 0.914529914529914,
      "fpr_ratio_vs_overall": 1.406969531401751
     },
     "Q3": {
      "n": 174,
      "alert_rate": 1.0,
      "fpr_legit": 1.0,
      "fpr_ratio_vs_overall": 1.5384620109720089
     },
     "Q4": {
      "n": 176,
      "alert_rate": 1.0,
      "fpr_legit": 1.0,
      "fpr_ratio_vs_overall": 1.5384620109720089
     }
    },
    "max_fpr_ratio": 1.5384620109720089,
    "min_fpr_ratio": 0.19617964350500075
   }
  },
  "note": "non-protected operational segments; no demographic attributes exist in either dataset"
 }
}
```
