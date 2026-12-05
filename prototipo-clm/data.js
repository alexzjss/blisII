export const TODAY = '2026-12-05';
export const STORAGE_KEY = 'blis-clm-prototype-v1';
export function seed() {
  const definitions = [
    ['alfa', 'Alfa Cloud', 'Infraestrutura em nuvem', 'Tecnologia', 30, '2027-02-28', true, 'AC', '#e7edef'],
    ['beta', 'Beta Sistemas', 'Licenciamento de software', 'Tecnologia', 30, '2027-02-28', true, 'BS', '#ece8f6'],
    ['gama', 'Gama Logística', 'Operação e distribuição', 'Logística', null, '2027-03-31', true, 'GL', '#f9ecde'],
    ['delta', 'Delta Facilities', 'Manutenção predial', 'Serviços', 60, '2026-12-31', true, 'DF', '#e2eee5'],
    ['elo', 'Elo Telecom', 'Conectividade corporativa', 'Tecnologia', 30, '2027-01-15', true, 'ET', '#e3edf9'],
    ['faro', 'Faro Consultoria', 'Consultoria de gestão', 'Consultoria', null, '2027-02-15', false, 'FC', '#f5e8e6'],
    ['iris', 'Íris Segurança', 'Monitoramento patrimonial', 'Serviços', 45, '2027-03-31', true, 'IS', '#eee9e0'],
    ['jade', 'Jade Energia', 'Fornecimento de energia', 'Serviços', 30, '2027-04-30', true, 'JE', '#edf1dd'],
    ['kora', 'Kora People', 'Benefícios corporativos', 'Pessoas', 60, '2027-05-31', true, 'KP', '#eee6f2'],
    ['lume', 'Lume Studio', 'Serviços de comunicação', 'Comunicação', 30, '2027-06-30', true, 'LS', '#f8edda'],
  ];
  const contracts = definitions.map((d, i) => ({
    id:d[0], supplier:d[1], title:d[2], category:d[3], notice:d[4], end:d[5], auto:d[6],
    initials:d[7], color:d[8], company:'horizonte', code:`CTR-2026-${String(i + 1).padStart(3,'0')}`,
    stage:'Vigente', start:'2026-02-01', owner:'Marina Costa', published:i !== 2,
    reviewed:i !== 2, gap:i === 2, archived:false, amendment:'none', shared:true,
    rescission:'Aviso de 30 dias para rescisão imotivada, sujeito às condições da cláusula 9.',
    liability:'Responsabilidade limitada ao valor pago nos últimos 12 meses, exceto dolo e obrigações de confidencialidade.',
    notes: [
      {id:`n-${i}-1`, date:'2026-01-28', author:'Marina Costa', shared:true, title:'Condições contratuais formalizadas', text:'Versão final registrada e disponibilizada à empresa. Consulte as cláusulas e suas evidências.'},
      {id:`n-${i}-2`, date:'2026-01-20', author:'Marina Costa', shared:false, title:'Nota interna da negociação', text:'Conferir a correspondência entre a proposta comercial e a versão formalizada antes de orientar a empresa.'}
    ]
  }));
  contracts.push({
    ...structuredClone(contracts[1]), id:'aurora-1', company:'aurora', code:'CTR-AV-001',
    supplier:'Órbita Dados', initials:'OD', title:'Plataforma de analytics', notice:45,
    notes:[{id:'av-note',date:'2026-02-02',author:'Marina Costa',shared:true,title:'Contrato formalizado',text:'Documento exclusivo da Aurora Ventures.'}]
  });
  return {
    version:1,
    companies:[
      {id:'horizonte',name:'Horizonte Tecnologia',initials:'HT',sector:'Tecnologia e inovação',owner:'Marina Costa',color:'#dfeae3'},
      {id:'aurora',name:'Aurora Ventures',initials:'AV',sector:'Investimentos e negócios',owner:'Marina Costa',color:'#ece6f5'}
    ],
    contracts,
    users:[
      {id:'u1',name:'Alex Almeida',email:'alex@example.test',role:'Administrador',company:'Escritório',active:true},
      {id:'u2',name:'Marina Costa',email:'marina@example.test',role:'Advogado',company:'Horizonte e Aurora',active:true},
      {id:'u3',name:'Rafael Lima',email:'rafael@example.test',role:'Empresa',company:'Horizonte Tecnologia',active:true}
    ],
    questions:[
      {id:'q1',contract:'alfa',company:'horizonte',author:'Rafael Lima',date:'2026-12-04',text:'A renovação da Alfa exige uma nova assinatura?',status:'Aberta',answer:''},
      {id:'q2',contract:'beta',company:'horizonte',author:'Rafael Lima',date:'2026-12-02',text:'Onde posso consultar o limite de responsabilidade?',status:'Respondida',answer:'A limitação consta na cláusula 12, página 8 do contrato da Beta Sistemas. O trecho está disponível na aba de achados.',answeredBy:'Marina Costa'}
    ],
    events:[
      {id:'e1',company:'horizonte',contract:'gama',title:'Lacuna identificada no contrato Gama',description:'O contrato remete a um aditivo não disponível. Revisão necessária.',author:'Análise demonstrativa',date:'2026-12-05',shared:false},
      {id:'e2',company:'horizonte',contract:'alfa',title:'Análise inicial publicada',description:'Prazo de aviso de 30 dias confirmado com base no contrato original.',author:'Marina Costa',date:'2026-12-04',shared:true},
      {id:'e3',company:'horizonte',contract:'beta',title:'Conclusões revisadas e publicadas',description:'Fontes disponibilizadas para a empresa.',author:'Marina Costa',date:'2026-12-03',shared:true}
    ],
    chats:[],
    settings:{alerts:'30, 15, 7 e 1 dias',timezone:'America/Sao_Paulo'}
  };
}
export function sourceText(c, type='renewal') {
  if (type === 'amendment') return 'Cláusula 2 — Fica alterada a antecedência de aviso para impedir a renovação automática do contrato para 60 (sessenta) dias corridos antes do término da vigência. Permanecem inalteradas as demais condições. Este aditivo produz efeitos a partir de 5 de dezembro de 2026.';
  if (type === 'rescission') return `Cláusula 9 — ${c.rescission} O aviso de rescisão é distinto do aviso para impedir a renovação automática.`;
  if (type === 'liability') return `Cláusula 12 — ${c.liability}`;
  if (c.gap) return 'Cláusula 8 — A renovação e os prazos de aviso observarão as condições do Aditivo 02, parte integrante deste instrumento. [Aditivo não disponível neste conjunto documental.]';
  if (c.auto === false) return 'Cláusula 8 — Este contrato não será renovado automaticamente. Sua prorrogação depende de manifestação expressa e formalização entre as partes.';
  return `Cláusula 8 — O contrato será renovado automaticamente por períodos de 12 meses, salvo aviso escrito com antecedência mínima de ${c.id === 'alfa' ? 30 : c.notice} dias corridos antes do término da vigência.`;
}
