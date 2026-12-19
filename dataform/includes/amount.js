// Authorized amount field per source_version. Only this mapping may change in an
// agent proposal; the rendering below and every assertion stay fixed.
const MAPPING = {
  1: "total_amount",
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
