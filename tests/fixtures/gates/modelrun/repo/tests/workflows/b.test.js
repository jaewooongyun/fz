const s = require("fs").readFileSync("scripts/model_sample_js.js", "utf8")
if (!s.includes("X = 1")) { console.log("FAIL model_sample_js.js 의 X 가 1 이 아니다"); process.exit(1) }
