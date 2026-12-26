import { Bars } from "./Bars";
import { Fields, type J } from "./parts";
export function InjectionChart({ data }: { data: J }) {
  const u = data.prompt_level?.undefended, d = data.prompt_level?.defended;
  const rows = ["DeviceInfo", "P_emaildomain", "nameDest", "analyst_note", "mcp_tool_description"].map((name) => ({ name, undefended: u?.by_channel_marker_rate?.[name], defended: d?.by_channel_marker_rate?.[name] }));
  return <><Bars title="Share of attacker payloads that reach the prompt" data={rows} series={[["undefended", 7], ["defended", 3]]} />
    <p>{data.prompt_level?.reading ?? "Prompt-level check only. It is not an attack-success rate."}</p>
    {["inj_defended", "inj_undefended"].map((k) => { const b = data.behaviour_level?.[k];
      return <div key={k}><h3>{k}</h3>{!b || b.status === "skipped" ? <p>Not run: needs a live-LLM replay</p> : <Fields data={b} />}</div>; })}
    <Fields data={{ n_cases: data.n_cases, n_adversarial: data.n_adversarial, n_clean_twins: data.n_clean_twins, structure_chars_in_prompt_rate: { undefended: u?.structure_chars_in_prompt_rate, defended: d?.structure_chars_in_prompt_rate } }} /></>;
}
