import { Fields, type J } from "./parts";
import { Bars } from "./Bars";
export function A5Chart({ data }: { data: J }) {
  const rows = Object.entries<J>(data).filter(([, v]) => v?.systems).map(([name, v]) => ({ name, llm_arbiter: v.systems.llm_arbiter?.weighted_expected_cost_per_case, rule_policy: v.systems.rule_policy?.weighted_expected_cost_per_case }));
  return <><Bars title="Cost per case: LLM arbiter and rule policy (fake LLM)" data={rows} series={[["llm_arbiter", 1], ["rule_policy", 5]]} /><Fields data={data} /></>;
}
