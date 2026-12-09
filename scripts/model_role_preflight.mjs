#!/usr/bin/env node
// Vendored from NolanFox/fox-ai skills/efficient-delivery/model-role-preflight.mjs (blob d4de5715,
// commit 1833243c, 2026-12-08). Keep in sync with the source; do not edit locally.
// Checks receipt consistency, not authenticity of evidence or latest model availability.
// Independently inspect the actual session traces. No model launch, network or mutation.
import {readFileSync} from "node:fs";
function validate(m){
 const e=[],h=(o,k)=>typeof o?.[k]==="string"&&o[k].trim().length>0,require=(ok,id)=>{if(!ok)e.push(id)};
 if(!m||typeof m!=="object"||Array.isArray(m))return ["invalid_receipt"];
 const s=m.selection||{},p=m.parent||{},c=m.capability||{},r=m.resources||{};
 require(m.schema===1&&["run_id","repo_commit","skill_commit","owner_scope_ref"].every(k=>h(m,k)),"run_binding");
 require(["autonomous_research_lead","coordinator","bounded_specialist","independent_reviewer"].includes(m.role),"role");
 require(["checked_at","provider_release_evidence","account_availability_evidence","latest_available_model","selected_model"].every(k=>h(s,k)),"current_model_evidence");
 require(s.selected_model===s.latest_available_model||(h(s,"exception_authority")&&h(s,"exception_reason")),"silent_downgrade");
 require(h(p,"response_evidence")&&h(p,"observed_model")&&p.observed_model===s.selected_model,"exact_response_model");
 require(h(m,"required_effort")&&p.observed_effort===m.required_effort&&h(p,"effort_evidence"),"effective_effort");
 require(p.mode==="standard"&&p.paid_fallback===false&&h(p,"billing_evidence"),"billing");
 require(["launcher","environment_evidence","project_access_evidence","scope_evidence"].every(k=>h(c,k)),"environment");
 require(["observed_capacity_evidence","parallelism_policy","ownership_plan"].every(k=>h(r,k)),"resource_plan");
 if(r.fixed_worker_ceiling!=null)require(h(r,"ceiling_reason")&&h(r,"ceiling_evidence")&&["owner_authorized","measured_capacity","provider_limit","security_boundary"].includes(r.ceiling_basis),"arbitrary_worker_ceiling");
 if(["autonomous_research_lead","coordinator"].includes(m.role)){
  require(c.launcher_kind==="delegation_capable"&&c.tools_disabled!==true&&c.subagents_forbidden!==true,"incompatible_launcher");
  require(c.representative_task_completed===true&&h(c,"actual_tool_use_evidence")&&h(c,"representative_output_evidence"),"actual_useful_work");
  if(m.role==="autonomous_research_lead"||m.delegation_required===true){
   const w=c.delegated_worker||{};
   require(w.parent_run_id===m.run_id&&w.worker_run_id!==m.run_id&&w.completed===true&&w.mode==="standard"&&w.paid_fallback===false&&["worker_run_id","observed_model","response_evidence","effort_evidence","authorized_task","output_evidence","parent_consumed_output_evidence"].every(k=>h(w,k)),"actual_delegation_and_adoption");
  }
 }
 require(h(m,"independent_verifier")&&h(m,"verification_evidence"),"independent_receipt_review");
 return e;
}
function selfTest(){
 const x={schema:1,run_id:"parent",repo_commit:"fixture",skill_commit:"fixture",owner_scope_ref:"fixture",role:"autonomous_research_lead",required_effort:"high",selection:{checked_at:"fixture",provider_release_evidence:"fixture",account_availability_evidence:"fixture",latest_available_model:"model-2",selected_model:"model-2"},parent:{observed_model:"model-2",response_evidence:"fixture",observed_effort:"high",effort_evidence:"fixture",mode:"standard",paid_fallback:false,billing_evidence:"fixture"},capability:{launcher:"fixture",launcher_kind:"delegation_capable",environment_evidence:"fixture",project_access_evidence:"fixture",scope_evidence:"fixture",actual_tool_use_evidence:"fixture",representative_output_evidence:"fixture",representative_task_completed:true,delegated_worker:{parent_run_id:"parent",worker_run_id:"child",observed_model:"worker",response_evidence:"fixture",effort_evidence:"fixture",mode:"standard",paid_fallback:false,authorized_task:"fixture",output_evidence:"fixture",completed:true,parent_consumed_output_evidence:"fixture"}},resources:{observed_capacity_evidence:"fixture",parallelism_policy:"adaptive",ownership_plan:"one integrator"},independent_verifier:"fixture",verification_evidence:"fixture"};
 const cases=[
 ["valid",a=>{},[]],
 ["wrong alias",a=>a.parent.observed_model="model-1",["exact_response_model"]],
 ["unverified latest",a=>delete a.selection.provider_release_evidence,["current_model_evidence"]],
 ["older model",a=>{a.selection.selected_model=a.parent.observed_model="model-1"},["silent_downgrade"]],
 ["correct version but isolated",a=>{a.capability.launcher_kind="single_model";a.capability.tools_disabled=true;a.capability.subagents_forbidden=true;delete a.capability.delegated_worker},["incompatible_launcher","actual_delegation_and_adoption"]],
 ["delegation only planned",a=>a.capability.delegated_worker.completed=false,["actual_delegation_and_adoption"]],
 ["unused child output",a=>delete a.capability.delegated_worker.parent_consumed_output_evidence,["actual_delegation_and_adoption"]],
 ["paid child",a=>a.capability.delegated_worker.paid_fallback=true,["actual_delegation_and_adoption"]],
 ["arbitrary cap",a=>a.resources.fixed_worker_ceiling=2,["arbitrary_worker_ceiling"]],
 ["measured cap",a=>Object.assign(a.resources,{fixed_worker_ceiling:2,ceiling_basis:"measured_capacity",ceiling_reason:"memory",ceiling_evidence:"fixture"}),[]],
 ["legitimate bounded reviewer",a=>{a.role="independent_reviewer";a.capability.launcher_kind="single_model";delete a.capability.delegated_worker},[]],
 ["missing independent evidence",a=>delete a.verification_evidence,["independent_receipt_review"]]
 ];
 return cases.map(([name,change,want])=>{const a=JSON.parse(JSON.stringify(x));change(a);const got=validate(a);return {name,pass:want.length?want.every(k=>got.includes(k)):got.length===0,errors:got}});
}
try {
 const arg=process.argv[2];
 if(arg==="--self-test"){const r=selfTest();console.log(JSON.stringify(r,null,2));process.exitCode=r.every(x=>x.pass)?0:1}
 else if(arg){const errors=validate(JSON.parse(readFileSync(arg,"utf8")));console.log(JSON.stringify({verdict:errors.length?"HOLD":"RECEIPT_STRUCTURE_PASS",errors},null,2));process.exitCode=errors.length?1:0}
 else {console.error("Supply receipt.json or --self-test");process.exitCode=2}
} catch(e){console.error("HOLD: "+e.message);process.exitCode=2}
