import {useMutation} from '@tanstack/react-query'
import {BrandCredit, CustomerBrand} from '../components/CustomerBrand'
import {useState} from 'react'
import {get,post} from '../api/client'
import {Button,Card} from '../components/ui'
import {fieldClass} from './Capture'

export function Contact(){
  const [text,setText]=useState('')
  const send=useMutation({mutationFn:()=>post('contact',{text})})
  return <main className="mx-auto max-w-2xl p-6">
    <CustomerBrand/>
    <h1 className="mt-4 mb-4 font-serif text-2xl font-medium text-teal">Sample books enquiry</h1>
    <Card title="Request a quote">
      {send.isSuccess?<p role="status">Your quote request has been sent to our team.</p>:<div className="grid gap-4">
        <p>Synthetic demo only. Include a fictional contact, quantity, size, fabrics, delivery location and required date.</p>
        <textarea className={fieldClass} aria-label="Your enquiry" rows={10} maxLength={12000} value={text} onChange={e=>setText(e.target.value)}/>
        <Button variant="secondary" onClick={async()=>setText((await get('intake/samples'))[0].text)}>Try a synthetic enquiry</Button>
        <Button disabled={text.trim().length<10||send.isPending} onClick={()=>send.mutate()}>Send enquiry</Button>
        {send.error && <p role="alert">{send.error.message}</p>}
      </div>}
    </Card>
    <div className="mt-4"><BrandCredit/></div>
  </main>
}
