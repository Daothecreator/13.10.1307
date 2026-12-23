model ElectroThermalBuckStage
  "Modelica 3.6 coupled electro-thermal junction temperature model for LM2596 (TO-263)"
  parameter Real R_theta_JA = 35.0 "Junction-to-ambient thermal resistance [K/W]";
  parameter Real C_th = 0.45 "Thermal capacitance of package + copper pour [J/K]";
  parameter Real T_amb = 298.15 "Ambient temperature [K] (25 degC)";
  parameter Real P_loss = 1.05 "IC switching + conduction power loss [W]";
  Real T_j(start = T_amb) "Junction temperature [K]";
  Real T_j_C "Junction temperature [degC]";
equation
  C_th * der(T_j) = P_loss - (T_j - T_amb) / R_theta_JA;
  T_j_C = T_j - 273.15;
  annotation(
    experiment(StartTime = 0, StopTime = 120, Tolerance = 1e-6),
    uses(Modelica(version = "4.0.0"))
  );
end ElectroThermalBuckStage;
