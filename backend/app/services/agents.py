import uuid
import json
from sqlalchemy.orm import Session
from app.models.schemas import AgentTraceLog
from app.services.llm import MultiLLMOrchestrator

class BaseAgent:
    def __init__(self, name: str, role: str, goal: str, instructions: str):
        self.name = name
        self.role = role
        self.goal = goal
        self.instructions = instructions

    def execute_task(self, context: str, orchestrator: MultiLLMOrchestrator, trace_id: str, db: Session) -> str:
        prompt = (
            f"You are the {self.name} acting as a {self.role}.\n"
            f"Your Goal: {self.goal}\n"
            f"Your Instructions:\n{self.instructions}\n\n"
            f"Current Execution Context:\n{context}\n\n"
            f"Solve the task and return a high-density, structured markdown response summarizing your work."
        )
        
        # Log Step Start Trace
        trace = AgentTraceLog(
            trace_id=trace_id,
            agent_name=self.name,
            step_name="EXECUTE_TASK_START",
            input_data=context[:2000],
            output_data="Processing..."
        )
        db.add(trace)
        db.commit()
        
        response = orchestrator.generate_response(prompt=prompt, system_instruction=f"Act strictly as the {self.role}.")
        
        # Log Step Complete Trace
        trace.step_name = "EXECUTE_TASK_COMPLETE"
        trace.output_data = response[:4000]
        db.commit()
        
        return response

# -------------------------------------------------------------
# Core Agent Definitions
# -------------------------------------------------------------
class IngestionCleanAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Data Cleaning Agent",
            role="World-Class Data Quality Architect",
            goal="Scan schema metadata, identify null outliers, and devise optimal cleanup scripts.",
            instructions="Examine columns, outline missing value counts, suggest cleaning tactics (Median, Mean, Mode), and justify the cleanup schema."
        )

class SchemaUnderstandingAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Schema Understanding Agent",
            role="Data Architect Consultant",
            goal="Analyze multi-table structures and catalog domain-specific metadata.",
            instructions="Map customer IDs, product columns, date indices, geographical sectors, and construct high-density descriptive data maps."
        )

class RelationshipDiscoveryAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Relationship Discovery Agent",
            role="Senior Systems Analyst",
            goal="Analyze keys and behavioral linkages between datasets to map correlations.",
            instructions="Analyze Jaccard overlays, Levenshtein similarities, Apriori parameters, and FP-Growth rule support scores to outline linkages."
        )

class AnalyticsAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Analytics Agent",
            role="Senior Business Intelligence Architect",
            goal="Compute key metrics, cohorts, and aggregations across datasets.",
            instructions="Identify growth trends, geographical distributions, customer spending profiles, and high-value correlation structures."
        )

class PredictionAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Prediction Agent",
            role="Machine Learning Engineer",
            goal="Forecast user behaviors, churn risks, and cluster metrics.",
            instructions="Outline predictive models (XGBoost classifiers, regression charts), explain mathematical weights, and list concrete churn indicators."
        )

class VisualizationAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Visualization Agent",
            role="UI/UX Product Designer",
            goal="Design high-density chart structures and graph nodes layouts.",
            instructions="Select precise data points for charting, suggest node linkages, and plan dense dashboard structures (Recharts, Plotly grids)."
        )

class RecommendationAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Recommendation Agent",
            role="Personalization Architect",
            goal="Formulate detailed product recommendations and risk maps based on user graphs.",
            instructions="Formulate association links, product pairings, collaborative groupings, and suggest high-impact user engagement campaigns."
        )

# -------------------------------------------------------------
# Agent Crew Orchestrator (State-Machine Routing)
# -------------------------------------------------------------
class AgentOrchestrator:
    def __init__(self, db_session: Session):
        self.db = db_session
        self.llm_orchestrator = MultiLLMOrchestrator(db_session)
        self.agents = {
            "cleaner": IngestionCleanAgent(),
            "schema_architect": SchemaUnderstandingAgent(),
            "discovery": RelationshipDiscoveryAgent(),
            "analyst": AnalyticsAgent(),
            "predictor": PredictionAgent(),
            "visualizer": VisualizationAgent(),
            "recommender": RecommendationAgent()
        }

    def execute_crew_workflow(self, prompt: str, schema_context: str, chat_history: str = "[]") -> dict:
        """
        Orchestrates an asynchronous multi-agent crew execution flow.
        Selects applicable agents, routes tasks, traces execution sequences,
        and aggregates outputs.
        """
        trace_id = str(uuid.uuid4())
        
        # Select active agents based on user prompt analysis
        active_agents = []
        lower_prompt = prompt.lower()
        
        if "clean" in lower_prompt or "missing" in lower_prompt:
            active_agents.append(self.agents["cleaner"])
        if "schema" in lower_prompt or "columns" in lower_prompt:
            active_agents.append(self.agents["schema_architect"])
        if "relationship" in lower_prompt or "correlation" in lower_prompt or "overlap" in lower_prompt:
            active_agents.append(self.agents["discovery"])
        if "predict" in lower_prompt or "churn" in lower_prompt or "future" in lower_prompt:
            active_agents.append(self.agents["predictor"])
        if "recommend" in lower_prompt or "buy together" in lower_prompt:
            active_agents.append(self.agents["recommender"])
            
        # Default fallback agents to maintain high analytical depth
        if not active_agents:
            active_agents = [self.agents["schema_architect"], self.agents["discovery"], self.agents["analyst"]]
            
        # Always inject Visualizer if charting indicators are found
        if "chart" in lower_prompt or "visual" in lower_prompt or "graph" in lower_prompt:
            active_agents.append(self.agents["visualizer"])

        try:
            history_data = json.loads(chat_history)
            history_str = "\n".join([f"{msg['role'].upper()}: {msg['content']}" for msg in history_data[-4:]])
        except Exception:
            history_str = ""

        accumulated_context = f"Conversation History:\n{history_str}\n\nUser Request: {prompt}\n\nDataset Schemas:\n{schema_context}\n"
        agent_reports = {}
        
        for agent in active_agents:
            report = agent.execute_task(
                context=accumulated_context,
                orchestrator=self.llm_orchestrator,
                trace_id=trace_id,
                db=self.db
            )
            agent_reports[agent.name] = report
            accumulated_context += f"\n--- {agent.name} Output Summary ---\n{report}\n"

        # Final Synthesis step
        synthesis_prompt = f"""
        Role: Lead Project Synthesis Architect
        Execution Trace ID: {trace_id}
        Context: The multi-agent crew has just finished a pipeline execution specifically for this trace.
        
        Agent Execution Traces:
        {json.dumps(agent_reports, indent=2)}
        
        Task: Using ONLY the data findings reported by the agents above, answer the original user prompt '{prompt}'. 
        If the data provided in the agent traces does not contain enough context to answer the question, do NOT use a generic fallback. Instead, ask the user to clarify which dataset and column they want you to evaluate.
        Do not hallucinate external data.
        """
        
        final_answer = self.llm_orchestrator.generate_response(synthesis_prompt)
        
        return {
            "trace_id": trace_id,
            "final_response": final_answer,
            "agent_runs": [
                {
                    "agent_name": agent.name,
                    "role": agent.role,
                    "report": agent_reports[agent.name]
                }
                for agent in active_agents
            ]
        }
