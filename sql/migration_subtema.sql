-- Sub-tema (seção) nas perguntas do checklist. Rodar UMA VEZ no SQL Editor do Supabase. Idempotente.
alter table checklist_template_itens add column if not exists subtema text;
