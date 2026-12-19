const BATCHES = ["A", "B", "C"];

const id = dataform.projectConfig.vars.batch;
if (!BATCHES.includes(id)) {
  throw new Error(`Invalid batch variable "${id}"; expected one of ${BATCHES.join(", ")}`);
}

module.exports = { id };
