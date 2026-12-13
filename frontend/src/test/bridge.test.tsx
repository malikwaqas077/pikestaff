/// <reference types="node" />
import {Lab,StaffReview,Tree,Provider,Schedule,Benchmark,Patterns,Compare} from "../pages/Lab"
import {Demo} from '../pages/Demo'
import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import {beforeAll,afterAll,afterEach,test,expect,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {QueryClientProvider,QueryClient} from '@tanstack/react-query'
import {MemoryRouter,Routes,Route} from 'react-router-dom'
import {Chat} from '../pages/Chat'
import {Capture} from '../pages/Capture'
import {Contact} from '../pages/Contact'
import {Configure} from '../pages/Configure'
import {Approvals} from '../pages/Approvals'
import {Comparison,JobActuals} from '../components/Actuals'
import {Alternatives} from '../components/Alternatives'
import {SessionProvider} from '../lib/session'
import {setApiUser,get} from '../api/client'
const child=spawn(process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python',['-m','tests.ui_bridge'],{cwd:'../backend'})
child.stderr.pipe(process.stderr)
const input=createInterface({input:child.stdout})[Symbol.asyncIterator]()
beforeAll(async()=>{
 expect((await input.next()).value).toBe('ready')
 vi.stubGlobal('fetch',async(url:string,opts:RequestInit)=>{
  child.stdin.write(JSON.stringify({url,method:opts.method||'GET',headers:Object.fromEntries(opts.headers as Iterable<[string,string]>),body:opts.body})+'\n')
  const [status,text]=JSON.parse((await input.next()).value!)
  return new Response(text,{status,headers:{'Content-Type':'application/json'}})
 })
},20000)
afterAll(()=>{child.stdin.end();vi.unstubAllGlobals()})
afterEach(cleanup)
function show(node:React.ReactNode){
 render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><SessionProvider>{node}</SessionProvider></MemoryRouter></QueryClientProvider>)
}
test('contact through staff review',async()=>{
 show(<Contact/>)
 fireEvent.click(screen.getByText('Try a synthetic enquiry'))
 await waitFor(()=>expect(screen.getByText('Send enquiry')).toBeEnabled())
 fireEvent.click(screen.getByText('Send enquiry'))
 await screen.findByText(/Your quote request/, {}, {timeout:5000})
 cleanup()
 show(<Configure/>)
 fireEvent.click(screen.getByText('Start from an enquiry'))
 fireEvent.click(screen.getByText('Contact form'))
 fireEvent.click(await screen.findByText(/#1 · form/))
 fireEvent.click(screen.getByText('Draft the spec'))
 await screen.findByText('Confirm spec')
 await waitFor(()=>expect(screen.getByText('Confirm spec')).toBeEnabled())
 fireEvent.click(screen.getByText('Confirm spec'))
 await screen.findByTestId('total-ex-vat')
},15000)
test('chat',async()=>{
 show(<Chat/>)
 fireEvent.change(screen.getByLabelText('Your message'),{target:{value:'50 A4 swatch books, 100x100, 2 fabrics with 4 colours each, UK courier 2027-12-01'}})
 fireEvent.click(screen.getByText('Send'))
 // Answer every remaining question: the first option button, or typed text where there are none.
 for(let i=0;i<30;i++){
  await waitFor(()=>expect(screen.queryByLabelText('Assistant is typing')).toBeNull())
  const confirm=screen.queryByText('Confirm and send request')
  if(confirm){fireEvent.click(confirm);break}
  const group=screen.queryByRole('group',{name:'Answer options'})
  const box=screen.getByLabelText('Your message') as HTMLTextAreaElement
  if(group&&!box.placeholder.includes('@')&&!/name|postcode/i.test(box.placeholder))fireEvent.click(group.querySelector('button')!)
  else{
   fireEvent.change(box,{target:{value:box.placeholder.includes('@')?'priya@example.com':/postcode/i.test(box.placeholder)?'LS1 4AP':'Priya Test'}})
   fireEvent.click(screen.getByText('Send'))
  }
 }
 await screen.findByText(/Your quote request/, {}, {timeout:5000})
},20000)
test('capture',async()=>{
 setApiUser('alex.admin')
 show(<Capture/>)
 fireEvent.click(await screen.findByText('Production planner: rush jobs'))
 expect(screen.getByRole('list',{name:'Timestamped transcript'})).toHaveTextContent('0:18')
 fireEvent.click(screen.getByText('Propose rules'))
 const rejects=await screen.findAllByText('Reject')
 expect(rejects).toHaveLength(4)
 expect(screen.getAllByRole('alert')[0]).toHaveTextContent('Needs a new option or rate')
 expect(screen.getByText('at 0:05')).toBeVisible()
 rejects.forEach(b=>fireEvent.click(b))
 fireEvent.click(screen.getAllByText('Accept')[0])
 fireEvent.click(screen.getByText(/Save decisions/))
 await waitFor(()=>expect(screen.queryByText('Accept')).toBeNull())
})
test('approval and actuals',async()=>{
 show(<Approvals/>)
 await screen.findByText('Quotes waiting (2)')
 cleanup()
 show(<Comparison/>)
 await screen.findAllByText('Draft rate change')
 cleanup()
 const q=(await get('quotes?status=accepted')).items[0]
 show(<JobActuals id={q.id}/>)
 fireEvent.click(await screen.findByText('Save actuals'))
 await screen.findByText('Actuals saved')
})
test('alternatives',async()=>{
 const spec=await get('example-spec')
 const apply=vi.fn()
 show(<Alternatives spec={{...spec,book_size:'a5',swatch_size:'200x300'}} blocked apply={apply}/>)
 fireEvent.click((await screen.findAllByText('Apply changes'))[0])
 expect(apply).toHaveBeenCalledOnce()
})

test('Pike walkthrough connects the board rule to the price and the labour review', async () => {
  const before = await get('quotes')
  show(<Demo/>)
  fireEvent.click(await screen.findByText('Test the heavier velvet', {}, {timeout:5000}))
  expect(screen.getByText(/£90.00 in extra materials/)).toBeVisible()
  expect(screen.getAllByText('£1,452.05')).toHaveLength(2)
  fireEvent.click(screen.getByText(/Alder Velvet · 420/))
  expect(screen.getByText('R-007 did not trigger.')).toBeVisible()
  fireEvent.click(screen.getByText('Compare completed jobs'))
  expect(screen.getByText('15% over estimate')).toBeVisible()
  expect((await get('quotes')).total).toBe(before.total)
},10000)

test('the heavier variant transfers into the working quotation', async () => {
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={['/demo']}><SessionProvider>
    <Routes><Route path="/demo" element={<Demo/>}/><Route path="/" element={<Configure/>}/></Routes>
  </SessionProvider></MemoryRouter></QueryClientProvider>)
  fireEvent.click(await screen.findByText('Test the heavier velvet', {}, {timeout:5000}))
  fireEvent.click(screen.getByText('Open this configuration in Quote'))
  await waitFor(()=>expect(screen.getByTestId('total-ex-vat')).toHaveTextContent('£1,452.05'), {timeout:5000})
},15000)

test('temporary broken rate flags the example without changing it',async()=>{
 show(<Configure/>)
 fireEvent.click(await screen.findByText('Test a broken rate'))
 await screen.findByText(/Flagged for review\./)
 expect(screen.getByTestId('total-ex-vat')).toHaveTextContent('£1,330.55')
})
test('specialist can revise the percentage',async()=>{
 show(<StaffReview/>)
 fireEvent.click(await screen.findByText('Not quite'))
 fireEvent.change(screen.getByLabelText(/Correction/),{target:{value:'Use 12%'}})
 fireEvent.click(screen.getByText('Review correction'))
 await screen.findByText(/extra 12%/)
})
test('tree protects small samples',async()=>{
 setApiUser('alex.admin')
 show(<Tree/>)
 const buttons=await screen.findAllByText('Propose as rule')
 expect(buttons.some(b=>b.hasAttribute('disabled'))).toBe(true)
})
test('override evidence links to saved jobs',async()=>{
 setApiUser('alex.admin')
 show(<Patterns/>)
 expect((await screen.findAllByText('Draft this rule')).length).toBeGreaterThanOrEqual(2)
 expect(document.querySelector('a[href^="/quotes/"]')).toBeTruthy()
})
test('both checks identify a conflict',async()=>{
 setApiUser('alex.admin')
 show(<Compare/>)
 expect(await screen.findAllByText(/conflicts with R-009d/)).toHaveLength(2)
})
test('benchmark reports the missed case',async()=>{
 setApiUser('alex.admin')
 show(<Benchmark/>)
 fireEvent.click(screen.getByText('Run standard prompt'))
 await screen.findByText(/Precision 87.5%/)
})
test('replay connection works offline',async()=>{
 setApiUser('alex.admin')
 show(<Provider/>)
 fireEvent.click(screen.getByText('Test connection'))
 await screen.findByText(/ms · Connected/)
})
test('rush order changes the factory queue',async()=>{
 show(<Schedule/>)
 await screen.findByText('Binding')
 fireEvent.click(screen.getByText(/What if we add/))
 await screen.findByText(/· Rush/)
 expect(screen.getAllByRole('listitem')).toHaveLength(11)
})

test('staff review correction has accessible labels and structure',async()=>{
 const {default:axe}=await import('axe-core')
 setApiUser('sam.designer')
 show(<main><Lab/></main>)
 fireEvent.click(await screen.findByText('Not quite'))
 const result=await axe.run(screen.getByRole('main'),{
   runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']},
   // Colour contrast requires real layout and is covered by the Playwright test.
   rules:{'color-contrast':{enabled:false}}
 })
 expect(result.violations.map(v=>v.id)).toEqual([])
})
