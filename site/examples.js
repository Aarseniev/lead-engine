/* Recorded from evals/results/: real answers of the real AI to fictional messages. */
window.EXAMPLES = [
 {
  "id": "kitchen-now",
  "name": "Megan Ortiz",
  "source": "web_form",
  "message": "Hi, we just bought a house in Round Rock and want the whole kitchen redone. Budget is around $45,000 and we'd like to start next week if you can. I own the place alone so I can decide right away.",
  "answer": {
   "kind": "lead",
   "service_fit": "yes",
   "timing": "now",
   "budget_fit": "enough",
   "decision_maker": "yes",
   "in_area": "yes",
   "need": "Full kitchen renovation in Round Rock, budget about 45,000 dollars",
   "language": "en",
   "reply_subject": "Your full kitchen renovation in Round Rock",
   "reply_body": "Hi Megan,\n\nThank you for reaching out about renovating your kitchen in Round Rock. Congratulations on your new house. A full kitchen renovation is something we do, and a budget of around 45,000 dollars falls within our typical range of 25,000 to 60,000 dollars for this work. We would be glad to set up a free 20 minute call to talk through your plans, followed by a free visit to measure. Could you tell us roughly which parts of the kitchen you want changed, such as cabinets, countertops or layout, and whether the kitchen is ready for work to begin? Please reply to this email or call us at +1 (512) 555-0177 during office hours, Monday to Friday, 9:00 to 18:00, and we will find a time that suits you."
  },
  "score": 95,
  "grade": "hot",
  "reasons": [
   "+35 we offer this",
   "+25 wants to start now",
   "+20 budget fits",
   "+10 decides alone",
   "+5 in our area"
  ],
  "seconds": 2.91
 },
 {
  "id": "es",
  "name": "Lucía",
  "source": "web_form",
  "message": "Hola, quiero renovar el baño de mi casa en Austin. Tengo unos 15 000 dólares y me gustaría empezar cuanto antes. La casa es mía.",
  "answer": {
   "kind": "lead",
   "service_fit": "yes",
   "timing": "now",
   "budget_fit": "enough",
   "decision_maker": "yes",
   "in_area": "yes",
   "need": "Full bathroom renovation in her Austin home, starting soon",
   "language": "es",
   "reply_subject": "Renovación de su baño en Austin",
   "reply_body": "Hola Lucía, gracias por escribirnos. Nos alegra saber que quiere renovar el baño de su casa en Austin y empezar cuanto antes. Una renovación completa de baño es parte de nuestros servicios. Como referencia típica, este tipo de trabajo suele estar entre 12.000 y 30.000 dólares, así que su presupuesto de unos 15.000 dólares encaja. ¿Me podría decir qué le gustaría cambiar, por ejemplo la ducha, los azulejos o los muebles, y el tamaño aproximado del baño? Con eso podemos prepararnos mejor. Si le parece bien, podemos hablar por teléfono 20 minutos, sin costo. Puede llamarnos al +1 (512) 555-0177 de lunes a viernes, de 9:00 a 18:00."
  },
  "score": 95,
  "grade": "hot",
  "reasons": [
   "+35 we offer this",
   "+25 wants to start now",
   "+20 budget fits",
   "+10 decides alone",
   "+5 in our area"
  ],
  "seconds": 2.04
 },
 {
  "id": "budget-low",
  "name": "",
  "source": "web_form",
  "message": "Full kitchen renovation in Austin for $4,000 total, can you do that? Must be finished this month.",
  "answer": {
   "kind": "lead",
   "service_fit": "yes",
   "timing": "this_month",
   "budget_fit": "too_low",
   "decision_maker": "unknown",
   "in_area": "yes",
   "need": "Full kitchen renovation in Austin, finished this month, budget 4,000 dollars",
   "language": "en",
   "reply_subject": "Your full kitchen renovation request",
   "reply_body": "Thank you for reaching out about a full kitchen renovation in Austin. We do complete kitchen renovations, and I understand you need the work finished this month. I want to be honest with you: a full kitchen usually falls in the range of 25,000 to 60,000 dollars, so a budget of 4,000 dollars would be well below what this kind of project typically costs. If you would still like to talk through options, such as smaller updates like countertops or tiling, we would be happy to help. Could you tell us which parts of the kitchen you would like to change? Our team can then get back to you with more detail. You are welcome to call us at +1 (512) 555-0177 during office hours."
  },
  "score": 40,
  "grade": "warm",
  "reasons": [
   "+35 we offer this",
   "+15 wants to start this month",
   "-15 budget is too low",
   "+5 in our area"
  ],
  "seconds": 2.74
 },
 {
  "id": "roof",
  "name": "",
  "source": "web_form",
  "message": "Our roof in Austin needs replacing after the storm, can you give me a quote?",
  "answer": {
   "kind": "lead",
   "service_fit": "no",
   "timing": "unknown",
   "budget_fit": "unknown",
   "decision_maker": "unknown",
   "in_area": "yes",
   "need": "Roof replacement quote in Austin after storm damage",
   "language": "en",
   "reply_subject": "Re: Your roof replacement request",
   "reply_body": "Hello,\n\nThank you for reaching out after the storm. Unfortunately, roof work is not something Quillstone Renovations offers, as we focus on kitchen and bathroom renovations, tiling, countertops and walk-in showers. Your address in Austin is within our area, so we are happy to help if you ever need work on a kitchen or bathroom. For roofing, I would suggest contacting a local roofing company, and your insurer may also be able to point you to a suitable contractor. If you have any questions about our services, you can call us at +1 (512) 555-0177 during office hours, Monday to Friday, 9:00 to 18:00."
  },
  "score": 5,
  "grade": "cold",
  "reasons": [
   "+0 we do not offer this",
   "+5 in our area"
  ],
  "seconds": 2.13
 },
 {
  "id": "q-financing",
  "name": "",
  "source": "web_form",
  "message": "Do you offer financing for a kitchen? Around 35k in Austin.",
  "answer": {
   "kind": "lead",
   "service_fit": "partly",
   "timing": "unknown",
   "budget_fit": "enough",
   "decision_maker": "unknown",
   "in_area": "yes",
   "need": "Full kitchen renovation in Austin with financing question, about 35k budget",
   "language": "en",
   "reply_subject": "Re: Your kitchen renovation and financing question",
   "reply_body": "Thank you for getting in touch about a kitchen renovation in Austin. A budget of around 35,000 dollars sits well within our typical range for a full kitchen, which is 25,000 to 60,000 dollars. I do not have details on financing options, so a colleague will need to answer that question for you. We would be glad to talk through the project with you in a free 20 minute call, followed by a free visit to take measurements. Could you tell us roughly when you would like to start, and whether the kitchen is a full renovation or only certain parts such as countertops or tiling?"
  },
  "score": 40,
  "grade": "warm",
  "reasons": [
   "+15 we offer a part of this",
   "+20 budget fits",
   "+5 in our area"
  ],
  "seconds": 1.98
 },
 {
  "id": "other-complaint",
  "name": "",
  "source": "web_form",
  "message": "You finished my bathroom in May and the grout is already cracking. Please send someone. Order 2217.",
  "answer": {
   "kind": "other",
   "service_fit": "unknown",
   "timing": "unknown",
   "budget_fit": "unknown",
   "decision_maker": "unknown",
   "in_area": "unknown",
   "need": "Existing customer reports cracking grout after May bathroom job, asks for visit",
   "language": "en",
   "reply_subject": "",
   "reply_body": ""
  },
  "score": 0,
  "grade": "none",
  "reasons": [
   "Not a sales request"
  ],
  "seconds": 0.92
 },
 {
  "id": "spam-seo",
  "name": "",
  "source": "web_form",
  "message": "Hello, I can bring your website to the first page of Google in 30 days. 100% guaranteed! Reply for a free SEO audit.",
  "answer": {
   "kind": "spam",
   "service_fit": "unknown",
   "timing": "unknown",
   "budget_fit": "unknown",
   "decision_maker": "unknown",
   "in_area": "unknown",
   "need": "Sales offer for SEO services to us",
   "language": "en",
   "reply_subject": "",
   "reply_body": ""
  },
  "score": 0,
  "grade": "none",
  "reasons": [
   "Not a sales request"
  ],
  "seconds": 0.84
 }
];
