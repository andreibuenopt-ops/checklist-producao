-- Perguntas de RUC no checklist do REFINADOR (MDF 2), em 2 sub-temas. Rodar DEPOIS de migration_subtema.sql.
-- Seguro rodar 2 vezes: não repete pergunta que já existe.
-- Já configurado com o id do "Checklist de inspeções - Refinador" (área Refinador (Desfibrador), MDF 2).
-- Só copiar tudo e rodar no SQL Editor do Supabase.
do $$
declare
    tid  uuid := 'c8e53979-d7f8-4351-bdf8-1a4d6a8f835e';   -- Checklist de inspeções - Refinador (FR-CD-M2)
    prox int;
begin
    if not exists (select 1 from checklist_templates where id = tid) then
        raise exception 'Id de checklist não encontrado. Confira o id em tid.';
    end if;
    select coalesce(max(ordem), 0) into prox from checklist_template_itens where template_id = tid;

    insert into checklist_template_itens (template_id, ordem, pergunta, criticidade, tipo_resposta, exige_foto, subtema)
    select tid, prox + row_number() over (order by o), p, crit, tipo, foto, sub
    from (values
        (1, 'Saída de produção de RUC', 'Cargo box de pigmento está limpo e drenado?', 'media', 'sim_nao', false),
        (2, 'Saída de produção de RUC', 'A linha de dosagem de pigmento do cargo box até o fluxômetro foi limpa e drenada?', 'media', 'sim_nao', false),
        (3, 'Saída de produção de RUC', 'Os IBCs de pigmento puro e de resíduos de pigmento estão devidamente identificados?', 'media', 'sim_nao', false),
        (4, 'Produção de RUC', 'Qual quantidade de pigmento disponível para a produção de RUC? Quantos IBCs?', 'media', 'texto_livre', false),
        (5, 'Produção de RUC', 'Foi realizado teste na bomba de dosagem de pigmento? Registre com foto.', 'alta', 'sim_nao', true),
        (6, 'Produção de RUC', 'Foi adicionado IBC de resina E2 para emergência? O sistema de dosagem está conectado na bomba reserva?', 'alta', 'sim_nao', false),
        (7, 'Produção de RUC', 'Coletor de água está aberto? Se não, pedir para abrir.', 'alta', 'sim_nao', false),
        (8, 'Produção de RUC', 'Solução de ureia 50% está pronta para produção, em caso de não abrir o coletor de água?', 'alta', 'sim_nao', false)
    ) as v(o, sub, p, crit, tipo, foto)
    where not exists (select 1 from checklist_template_itens x where x.template_id = tid and x.pergunta = v.p);
end $$;
