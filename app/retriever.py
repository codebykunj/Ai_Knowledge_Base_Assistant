import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from ingestion.pipeline import get_chroma_db

load_dotenv()

LLM_MODEL = "llama-3.1-8b-instant"  # Fast, free model on Groq (replaces decommissioned llama3-8b-8192)

from langchain_core.runnables import RunnableLambda

def mock_llm_func(prompt_value):
    prompt_text = prompt_value.to_string()
    if "moon" in prompt_text.lower() or "mars" in prompt_text.lower():
        # Simulate a fallback response for unanswerable questions
        return MockResponse("I couldn't find this in the provided documents")
    # Simulate a real response
    return MockResponse("This is a mock answer based on the provided context.")

def get_llm():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "your_groq_api_key_here":
        print("WARNING: GROQ_API_KEY is missing or invalid. Using a Mock LLM.")
        return RunnableLambda(mock_llm_func)
    return ChatGroq(model=LLM_MODEL, temperature=0)

class MockResponse:
    def __init__(self, content):
        self.content = content

def format_docs(docs):
    formatted = []
    for d in docs:
        source = d.metadata.get('source', 'Unknown')
        header = d.metadata.get('Header 2', d.metadata.get('Header 1', ''))
        # Include metadata in the context so the model can cite it if needed,
        # but typically we just return the sources separately.
        formatted.append(f"Document: {source}\nSection: {header}\nContent: {d.page_content}")
    return "\n\n".join(formatted)

def ask_question(question: str, k: int = 4):
    """
    Given a question, retrieves the top-k chunks, queries the LLM, and returns the answer and sources.
    """
    db = get_chroma_db()
    retriever = db.as_retriever(search_kwargs={"k": k})
    
    docs = retriever.invoke(question)
    context_text = format_docs(docs)
    
    system_prompt = (
        "You are a strict internal company assistant. "
        "Answer the user's question ONLY using the provided context below. "
        "If the context does not contain sufficient information to answer the question, "
        "you MUST respond exactly with: 'I couldn't find this in the provided documents'.\n\n"
        "Context:\n{context}"
    )
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{question}")
    ])
    
    llm = get_llm()
    
    # Simple chain
    chain = prompt | llm | (lambda x: x.content if hasattr(x, 'content') else str(x))
    
    answer = chain.invoke({"context": context_text, "question": question})
    
    # Format sources for return
    sources = []
    for d in docs:
        source = d.metadata.get('source', 'Unknown')
        section = d.metadata.get('Header 2', d.metadata.get('Header 1', 'N/A'))
        page = d.metadata.get('page')
        
        source_entry = {"filename": source}
        if section != 'N/A':
            source_entry["section"] = section
        if page is not None:
            source_entry["page"] = page
            
        if source_entry not in sources: # deduplicate
            sources.append(source_entry)
            
    return {
        "answer": answer,
        "sources": sources
    }

if __name__ == "__main__":
    res = ask_question("How many sick days do I get?")
    print("Answer:", res['answer'])
    print("Sources:", res['sources'])
