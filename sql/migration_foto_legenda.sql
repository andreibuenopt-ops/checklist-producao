-- Foto com explicação opcional (legenda). Rodar UMA VEZ no SQL Editor do Supabase. Idempotente.
alter table checklist_fotos add column if not exists legenda text not null default '';
