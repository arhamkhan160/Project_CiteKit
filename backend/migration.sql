-- CiteKit database setup. Run in Supabase Dashboard > SQL Editor.
--
-- Works on a new project and upgrades an existing one; safe to run again.
-- Deletes no data, but REPLACES EVERY row-level security policy on the
-- tables below, so copy any custom policies first.

BEGIN;

-- ============ Tables ============

CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    name VARCHAR(100),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.projects (
    project_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.thread (
    thread_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    title TEXT,
    summary TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Papers, shared between all users
CREATE TABLE IF NOT EXISTS public.reference (
    doi TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    abstract TEXT,
    year INT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.reference ADD COLUMN IF NOT EXISTS author TEXT;
ALTER TABLE public.reference ADD COLUMN IF NOT EXISTS download_url TEXT;

CREATE TABLE IF NOT EXISTS public.reference_metrics (
    doi TEXT PRIMARY KEY REFERENCES public.reference(doi) ON DELETE CASCADE,
    times_cited INT,
    recent_citations INT,
    relative_citation_ratio FLOAT,
    field_citation_ratio FLOAT,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Papers saved to a project
CREATE TABLE IF NOT EXISTS public.project_reference (
    project_id UUID NOT NULL REFERENCES public.projects(project_id) ON DELETE CASCADE,
    doi TEXT NOT NULL REFERENCES public.reference(doi) ON DELETE CASCADE,
    add_time TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (project_id, doi)
);

CREATE TABLE IF NOT EXISTS public.chat (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    query TEXT NOT NULL,
    search_terms TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.chat ADD COLUMN IF NOT EXISTS thread_id UUID
    REFERENCES public.thread(thread_id) ON DELETE CASCADE;

-- Older databases link chats to projects directly and require that column
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'chat'
          AND column_name = 'project_id'
    ) THEN
        ALTER TABLE public.chat ALTER COLUMN project_id DROP NOT NULL;
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS public.chat_results (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_id BIGINT NOT NULL REFERENCES public.chat(id) ON DELETE CASCADE,
    doi TEXT NOT NULL REFERENCES public.reference(doi),
    score DOUBLE PRECISION,
    critic_reasoning TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
ALTER TABLE public.chat_results ADD COLUMN IF NOT EXISTS rank_score DOUBLE PRECISION;

CREATE INDEX IF NOT EXISTS idx_projects_user ON public.projects(user_id);
CREATE INDEX IF NOT EXISTS idx_thread_project ON public.thread(project_id);
CREATE INDEX IF NOT EXISTS idx_chat_thread ON public.chat(thread_id);
CREATE INDEX IF NOT EXISTS idx_chat_results_chat ON public.chat_results(chat_id);

-- ============ Vectors (meaning-based search) ============
-- Server only: users get no access to these tables or functions.
-- 384 numbers per vector, as produced by app/services/embeddings.py.

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
GRANT USAGE ON SCHEMA extensions TO service_role;

CREATE TABLE IF NOT EXISTS public.paper_embeddings (
    doi TEXT PRIMARY KEY REFERENCES public.reference(doi) ON DELETE CASCADE,
    model TEXT NOT NULL,
    embedding extensions.vector(384) NOT NULL
);

-- Text of open-access papers, for questions about the full paper
CREATE TABLE IF NOT EXISTS public.paper_passages (
    doi TEXT NOT NULL REFERENCES public.reference(doi) ON DELETE CASCADE,
    passage_no INT NOT NULL,
    page INT NOT NULL,
    content TEXT NOT NULL,
    model TEXT NOT NULL,
    embedding extensions.vector(384) NOT NULL,
    PRIMARY KEY (doi, passage_no)
);

-- No vector index: comparing every row stays exact and is fast for tens of
-- thousands of papers. Beyond that, add
--   CREATE INDEX ON public.paper_embeddings
--       USING hnsw (embedding extensions.vector_cosine_ops);
CREATE OR REPLACE FUNCTION public.match_papers(
    query_embedding extensions.vector(384), model_name TEXT, match_count INT,
    year_from INT DEFAULT NULL, year_to INT DEFAULT NULL
) RETURNS TABLE (
    doi TEXT, title TEXT, abstract TEXT, author TEXT, year INT,
    cited_by_count INT, similarity FLOAT
) LANGUAGE sql STABLE SET search_path = '' AS $$
    SELECT r.doi, r.title, r.abstract, r.author, r.year,
           COALESCE(m.times_cited, 0),
           1 - (e.embedding OPERATOR(extensions.<=>) query_embedding)
    FROM public.paper_embeddings e
    JOIN public.reference r ON r.doi = e.doi
    LEFT JOIN public.reference_metrics m ON m.doi = e.doi
    WHERE e.model = model_name
      AND (year_from IS NULL OR r.year >= year_from)
      AND (year_to IS NULL OR r.year <= year_to)
    ORDER BY e.embedding OPERATOR(extensions.<=>) query_embedding
    LIMIT match_count;
$$;

CREATE OR REPLACE FUNCTION public.match_passages(
    query_embedding extensions.vector(384), model_name TEXT, paper_doi TEXT,
    match_count INT
) RETURNS TABLE (passage_no INT, page INT, content TEXT, similarity FLOAT)
LANGUAGE sql STABLE SET search_path = '' AS $$
    SELECT p.passage_no, p.page, p.content,
           1 - (p.embedding OPERATOR(extensions.<=>) query_embedding)
    FROM public.paper_passages p
    WHERE p.doi = paper_doi AND p.model = model_name
    ORDER BY p.embedding OPERATOR(extensions.<=>) query_embedding
    LIMIT match_count;
$$;

REVOKE ALL ON FUNCTION public.match_papers, public.match_passages
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.match_papers, public.match_passages TO service_role;

-- ============ Profile created on signup ============

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
    INSERT INTO public.profiles (id, name)
    VALUES (NEW.id, COALESCE(LEFT(NEW.raw_user_meta_data->>'name', 100), 'User'));
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

CREATE OR REPLACE FUNCTION public.update_updated_at_column()
RETURNS TRIGGER LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS update_profiles_updated_at ON public.profiles;
CREATE TRIGGER update_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();

-- ============ Row-level security ============
-- Policies add up, so one leftover permissive policy would undo the rest.

DO $$
DECLARE
    t TEXT;
    p TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'profiles', 'projects', 'thread', 'reference', 'reference_metrics',
        'project_reference', 'chat', 'chat_results',
        'paper_embeddings', 'paper_passages'
    ] LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('REVOKE ALL ON public.%I FROM anon, authenticated', t);
        EXECUTE format('GRANT ALL ON public.%I TO service_role', t);
        FOR p IN SELECT policyname FROM pg_policies
                 WHERE schemaname = 'public' AND tablename = t
        LOOP
            EXECUTE format('DROP POLICY %I ON public.%I', p, t);
        END LOOP;
    END LOOP;
END $$;

-- No longer used by the app; present only in older databases
ALTER TABLE IF EXISTS public.authors ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.reference_authors ENABLE ROW LEVEL SECURITY;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.projects, public.thread, public.project_reference,
    public.chat, public.chat_results
    TO authenticated;
GRANT SELECT, UPDATE ON public.profiles TO authenticated;
-- Paper data is read-only for users; the backend writes it with the service key
GRANT SELECT ON public.reference, public.reference_metrics TO authenticated;

CREATE POLICY "Own profile" ON public.profiles FOR ALL TO authenticated
    USING (id = (SELECT auth.uid()));

CREATE POLICY "Own projects" ON public.projects FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()));

-- The subqueries below also obey the policies of the tables they read, so
-- each one only sees the caller's own rows.
CREATE POLICY "Threads of own projects" ON public.thread FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.projects p
                   WHERE p.project_id = thread.project_id
                     AND p.user_id = (SELECT auth.uid())));

CREATE POLICY "Saved papers of own projects" ON public.project_reference
    FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.projects p
                   WHERE p.project_id = project_reference.project_id
                     AND p.user_id = (SELECT auth.uid())));

CREATE POLICY "Chats of own threads" ON public.chat FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.thread t
                   WHERE t.thread_id = chat.thread_id));

CREATE POLICY "Results of own chats" ON public.chat_results FOR ALL TO authenticated
    USING (EXISTS (SELECT 1 FROM public.chat c
                   WHERE c.id = chat_results.chat_id));

CREATE POLICY "Signed-in users read papers" ON public.reference
    FOR SELECT TO authenticated USING (true);

CREATE POLICY "Signed-in users read metrics" ON public.reference_metrics
    FOR SELECT TO authenticated USING (true);

COMMIT;
