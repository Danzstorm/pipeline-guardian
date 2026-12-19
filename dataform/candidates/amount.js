// Candidate replacement for includes/amount.js, validated in a sandbox suffix.
// Evidence: contracts/02-contrato.md version 2 (amount, decimal string, same unit).
const MAPPING = {
  1: "total_amount",
  2: "amount",
};

function expression(payload) {
  const branches = Object.entries(MAPPING).map(([version, key]) => {
    if (!/^[1-9][0-9]*$/.test(version) || !/^[a-z_]+$/.test(key)) {
      throw new Error(`Invalid amount mapping ${version} -> ${key}`);
    }
    return `WHEN ${version} THEN SAFE_CAST(JSON_VALUE(${payload}, '$.${key}') AS NUMERIC)`;
  });
  return `CASE source_version ${branches.join(" ")} ELSE NULL END`;
}

module.exports = { MAPPING, expression };
