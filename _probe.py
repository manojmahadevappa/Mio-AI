import sys
try:
    import pipecat.processors.aggregators.openai_llm_context as m
    print("MODULE ATTRS:", [x for x in dir(m) if not x.startswith('_')])
except Exception as e:
    print("ERROR:", e)

try:
    from pipecat.services.groq import GroqLLMService
    llm = GroqLLMService.__dict__
    print("GROQ METHODS:", [k for k in llm.keys() if not k.startswith('_')])
except Exception as e:
    print("ERROR:", e)

try:
    from pipecat.pipeline.pipeline import Pipeline
    print("Pipeline OK")
    from pipecat.pipeline.task import PipelineTask, PipelineParams
    print("PipelineTask OK")
    from pipecat.pipeline.runner import PipelineRunner
    print("PipelineRunner OK")
except Exception as e:
    print("Pipeline ERROR:", e)

try:
    from pipecat.processors.aggregators.openai_llm_context import OpenAILLMContext
    print("OpenAILLMContext OK")
except Exception as e:
    print("OpenAILLMContext ERROR:", e)

try:
    from pipecat.services.groq import GroqLLMService
    agg = GroqLLMService.create_context_aggregator
    print("create_context_aggregator OK:", agg)
except Exception as e:
    print("create_context_aggregator ERROR:", e)
