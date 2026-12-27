from ui import *
from forest import *
import writer_ai as ai
import studio_data as sd
from functools import partial

class Job(QThread):
    def __init__(self,fn,done,parent):
        super().__init__(parent);self.fn=fn;self.done=done
        self.finished.connect(self.finish)
    def run(self):
        self.error='';self.result=None
        try:self.result=self.fn()
        except (ValueError,ConnectionError,TimeoutError) as e:self.error=str(e)[:220]
        except Exception as e:self.error='처리할 수 없습니다. 설정과 연결을 확인하세요. ('+type(e).__name__+')'
        finally:self.fn=None
    @Slot()
    def finish(self):
        try:self.done(self.result,self.error)
        finally:self.parent().workers.discard(self);self.deleteLater()

class Assistance:
    def worker(self,fn,done):
        j=Job(fn,done,self);self.workers.add(j)
        try:j.start()
        except RuntimeError:
            self.workers.discard(j);j.deleteLater();raise
    def initAI(self):
        self.settings=dict(engine=ai.LOCAL,model=str(ai.MODEL) if ai.MODEL.is_file() else '',exe=str(ai.EXE) if ai.EXE.is_file() else '',ollama='qwen3:8b',cpu=False,effort='high',limit=2500,budget=2.)
        self.settings.update(self.store.option('ai',{}));self.running=False
        self.settings.setdefault('pcEngine',self.settings['engine'] if self.settings['engine'] in (ai.LOCAL,ai.OLLAMA) else '')
        self.aikey=ai.read_key(self.store.home)
        self.aiSessions={};self.aiPending=None;self.aiResult=None
        self.keySaved=bool(self.aikey)
        self.mode=combo([ai.LOCAL,ai.OLLAMA,ai.PAID]);choose(self.mode,self.settings['engine'])
        self.task=combo(list(ai.TASKS));self.query=area('','추가 요청을 적어 주세요.',68);self.query.setMaximumHeight(85)
        self.aiInfo=label('','muted',True)
        self.scope=QCheckBox('직전 화 마지막 800자 포함');self.scope.setChecked(True)
        self.facts=QCheckBox('관련 설정과 복선 포함');self.facts.setChecked(True)
        def taskChanged(task):
            special=task in ('설정 근거 질의','회차 전환부 검토')
            self.scope.setVisible(not special);self.facts.setVisible(not special)
            if task!=getattr(self,'evidenceTask',None):self.refSelections=[]
        self.task.currentTextChanged.connect(taskChanged)
        self.sendBtn=btn('요청 내용 검토',self.requestAI,'page','primary')
        self.aiView=area('','AI의 답변이 여기에 표시됩니다.',125);self.aiView.setReadOnly(True)
        self.jumpProof=btn('근거 구절 보기',self.jumpQuote,role='link')
        self.jumpProof.hide()
        self.applyBtn=btn('수정안 비교',self.compareAI,role='outline')
        self.keepBtn=btn('메모로 저장',self.keepAI,role='outline')
        self.applyBtn.setEnabled(False);self.keepBtn.setEnabled(False)
        self.mode.currentTextChanged.connect(self.modelChanged);self.modelChanged()
        self.mode.textActivated.connect(self.rememberPC)
        return panel(col(box(label('집필 도우미','bold'),1,btn('PC AI 간편 설치',self.setupLocal,role='link'),btn('',self.settingsAI,'settings',tip='AI 설정')),self.mode,self.aiInfo,self.task,self.query,self.facts,self.scope,self.sendBtn,(self.aiView,1),self.jumpProof,box(self.applyBtn,self.keepBtn),btn('API 사용 기록',self.logAI,'clock'),pad=15,gap=9),'side')
    def rememberPC(self,engine):
        if engine not in (ai.LOCAL,ai.OLLAMA):return
        settings=dict(self.settings,engine=engine,pcEngine=engine)
        try:self.store.put('ai',settings)
        except Exception:
            self.note('AI 선택을 저장하지 못했습니다. 서재 쓰기 권한을 확인하세요.');return
        self.settings=settings
        self.modelChanged()
    def setupLocal(self):
        from local_setup import setup
        setup(self)
    def modelChanged(self):
        m=self.mode.currentText()
        if hasattr(self,'paidConsent') and self.paidConsent and self.store.pref(self.bid,'locked',False):
            self.endPaidIdeas();self.showIdea()
        if m==ai.OLLAMA:
            self.aiInfo.setText('이 PC에서 사용  /  '+self.settings['ollama'])
            return
        if m==ai.PAID and hasattr(self,'bid') and self.store.pref(self.bid,'locked',False):
            self.aiInfo.setText('작품 설정에서 외부 전송을 차단했습니다.');return
        self.aiInfo.setText('실행 전 비용을 확인합니다. 원고 일부가 외부로 전송됩니다.' if m==ai.PAID else '이 PC에서만 처리합니다. 모델을 준비하지 않아도 기본 집필은 가능합니다.')
    def settingsAI(self):
        self.guide('settingsAI')
        d,l=dialog(self,'AI 설정',580);s=self.settings
        l.addWidget(label('내 PC  /  llama.cpp','accent'))
        exe=field(s['exe'],'llama-server.exe 경로');model=field(s['model'],'GGUF 모델 경로')
        def browse(w,f):
            path,_=QFileDialog.getOpenFileName(d,'파일 선택','',f)
            if path:w.setText(path)
        for w,f in [(exe,'서버 (llama-server.exe)'),(model,'모델 (*.gguf)')]:l.addLayout(box(w,btn('찾기',partial(browse,w,f),'folder','outline')))
        cpu=QCheckBox('CPU만 사용');cpu.setChecked(s['cpu']);l.addWidget(cpu)
        def openSetup():
            changed=(key.text()!=self.aikey or remember.isChecked()!=self.keySaved or exe.text()!=s['exe']
                or model.text()!=s['model'] or cpu.isChecked()!=s['cpu'] or ol.text()!=s['ollama']
                or effort.currentText()!=s['effort'] or limit.value()!=s['limit'] or budget.value()!=s['budget'])
            if not changed or ask(d,'변경한 설정을 저장하지 않고 설치를 열까요?'):d.done(2)
        ol=field(s['ollama']);l.addLayout(box(label('Ollama 모델'),ol,btn('PC AI 간편 설치',openSetup,role='outline')))
        l.addWidget(sep());l.addWidget(label('OpenAI  /  '+ai.MODEL_ID,'accent'))
        key=field(self.aikey,'이 프로그램에서 사용할 API 키');key.setEchoMode(QLineEdit.Password);l.addWidget(key)
        shared=bool(ai.key_paths(self.store.home)[1])
        remember=QCheckBox('Windows 계정으로 키 보호 및 저장'+(' (기본, 휴대폰 연습, 외부 집필 연습 공통)' if shared else ' (이 서재만)'))
        remember.setChecked(self.keySaved);l.addWidget(remember)
        effort=combo(['low','medium','high','xhigh','max']);choose(effort,s['effort']);effort.setMinimumWidth(112)
        limit=QSpinBox();limit.setRange(500,16000);limit.setValue(s['limit']);limit.setMinimumWidth(105)
        budget=QDoubleSpinBox();budget.setRange(0.,10000.);budget.setDecimals(2);budget.setValue(s['budget']);budget.setPrefix('US$ ')
        l.addLayout(box(label('추론'),effort,1,label('최대 출력 토큰'),limit));l.addLayout(box(label('이 서재의 하루 추정 상한'),1,budget))
        l.addWidget(label('저장한 키를 공유해도 상한은 서재별로 따로 계산합니다. 요청할 때마다 보낼 내용과 금액을 확인합니다. 실제 청구액은 다를 수 있습니다.','muted',True));l.addLayout(endrow(d))
        result=d.exec()
        if result==2:return self.setupLocal()
        if not result:return
        secret=key.text().strip()
        if secret and not ai.valid_key(secret):return msg(self,'API 키 안에 공백이나 잘못된 문자가 있습니다. 저장하지 않았습니다.')
        try:
            if remember.isChecked() and secret:ai.save_key(self.store.home,secret)
            elif self.keySaved:ai.save_key(self.store.home,'')
        except Exception as e:return msg(self,str(e))
        self.endPaidIdeas();self.showIdea()
        self.aikey=secret;self.keySaved=bool(secret and remember.isChecked())
        engine=self.mode.currentText()
        pc=engine if engine in (ai.LOCAL,ai.OLLAMA) else s['pcEngine']
        self.settings=dict(engine=engine,pcEngine=pc,exe=exe.text().strip(),model=model.text().strip(),cpu=cpu.isChecked(),ollama=ol.text().strip(),effort=effort.currentText(),limit=limit.value(),budget=budget.value())
        self.store.put('ai',self.settings)
        self.modelChanged()
    def sharedSpend(self):
        _,profiles=ai.key_paths(self.store.home)
        if not profiles:return ''
        used=ai.allowance(self.store)
        total=used['spent'];held=used['held']
        for profile in profiles:
            path=profile.parent/'library.sqlite3'
            if profile.parent==self.store.home:continue
            try:
                path.stat()
                db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.15)
                try:
                    spent,reserved=db.execute('select coalesce(sum(cost),0),coalesce(sum(case when cost is null then coalesce(reserved,?) else 0 end),0) from charges where stamp like ?',
                                              (ai.LEGACY_RESERVE,now()[:10]+'%')).fetchone()
                    total+=spent;held+=reserved
                finally:db.close()
            except FileNotFoundError:continue
            except (OSError,sqlite3.Error,TypeError):return '다른 서재 기록 확인 불가 / 상한은 서재별로 적용됩니다.'
        return f'오늘 기본 및 연습 서재 합계  /  추정 US$ {total:.4f}  /  유보 US$ {held:.4f}  (상한은 각각 적용)'
    def logAI(self):
        self.guide('logAI')
        d,l=dialog(self,'유료 API 요청 기록',700,450)
        if summary:=self.sharedSpend():l.addWidget(label(summary,'accent',True))
        v=area();v.setReadOnly(True)
        rows=[]
        for r in self.store.all('select * from charges order by id desc'):
            if r['task'] not in ai.TASKS:r['task']='기존 요청'
            amount=(f"US$ {r['cost']:.6f}" if r['cost'] is not None else
                    f"사용량 미확인 / 예산 유보 US$ {r['reserved'] or ai.LEGACY_RESERVE:.6f}")
            rows.append(f"{r['stamp']}  {r['model']}  {r['effort']}  /  {r['task']}\n{r['usage']}    {r['status']}    {amount}")
        v.setPlainText('\n\n'.join(rows) or '유료 API 요청이 없습니다.')
        l.addWidget(label('원고와 키는 기록하지 않습니다. 금액은 모델 단가를 적용한 추정치입니다.','muted'));l.addWidget(v);l.addWidget(btn('닫기',d.accept,role='primary'));d.exec()
    def requestAI(self):
        task=self.task.currentText()
        if task not in ai.TASKS:return
        if self.running or not self.flush():return
        s=dict(self.settings,engine=self.mode.currentText());paid=s['engine']==ai.PAID
        if paid and self.store.pref(self.bid,'locked',False):return msg(self,'이 작품은 외부 전송이 차단되어 있습니다.')
        if task in ('설정 근거 질의','회차 전환부 검토') and not self.refSelections:
            return self.evidence() if task=='설정 근거 질의' else self.transition()
        if paid and not self.aikey:self.settingsAI();return
        if paid and not ai.valid_key(self.aikey):return msg(self,'AI 설정에서 API 키를 확인하세요. 전송하지 않았습니다.')
        if s['engine']==ai.LOCAL and not all(Path(s[x]).is_file() for x in ['exe','model']):self.setupLocal();return
        if paid:self.guide('paid')
        r=self.store.ep(self.eid)
        sel=self.editor.textCursor();i=index(r['body'],sel.selectionStart());j=index(r['body'],sel.selectionEnd())
        if i==j:i,j=0,len(r['body'])
        selected=r['body'][i:j]
        if not selected.strip() and not self.query.toPlainText().strip():return msg(self,'원고나 요청 내용을 입력하세요.')
        previous=next((a for a in self.eps if a['pos']==r['pos']-1),None) if self.scope.isChecked() else None
        prev=previous['body'][-800:] if previous else ''
        self.refresh()
        cards=[]
        if self.facts.isChecked():
            for c in self.related():
                if c['kind']=='사전' or (c['origin'] and c['origin']>r['pos']):continue
                copy=dict(c)
                if c['source'] and c['quote'] and c['quote'] not in self.store.ep(c['source'])['body']:
                    copy['quote']='';copy['detail']+=' (근거가 변경되어 미확인)'
                cards.append(copy)
        special=task in ('설정 근거 질의','회차 전환부 검토')
        sources=list(self.refSelections) if special else []
        if special:
            positions={e['id']:e['pos'] for e in self.eps}
            eligible={x['id']:x['name']+'  '+x['body'] for x in self.store.records(self.bid,'사실')
                      if x.get('state')=='확정' and sd.visible(x,positions,r['pos'],self.audience)}
            if any(eligible.get(k)!=value for k,value in self.evidenceIds.items()):
                self.refSelections=[];return msg(self,'설정이나 공개 시점이 바뀌었습니다. 근거를 다시 고르세요.')
            if self.evidenceEp!=self.eid or self.evidenceTask!=task or any(positions.get(e)!=p or p>r['pos'] or self.store.ep(e)['rev']!=rev for p,_,e,rev in sources):
                self.refSelections=[];return msg(self,'원고나 요청이 바뀌었습니다. 참고 자료를 다시 고르세요.')
            prompt=ai.TASKS[task]+'\n시점  '+self.audience+'\n'+self.query.toPlainText()+'\n[선택한 참고 자료]\n'+'\n\n'.join(f'{p}화  {t}' for p,t,_,_ in self.refSelections)
        else:
            if cards:
                dlg,layout=dialog(self,'참고할 설정 선택',550,455)
                checks=QListWidget();layout.addWidget(checks)
                for n,card in enumerate(cards):
                    it=item(checks,card['name']+' / '+card['detail'][:90],n)
                    it.setCheckState(Qt.Unchecked if card.get('known') else Qt.Checked)
                layout.addWidget(label('공개 조건이 있는 기록은 기본 제외됩니다. 다음 화면에서 실제 요청을 확인하세요.','muted',True))
                layout.addLayout(endrow(dlg,'선택 완료'))
                if not dlg.exec():return
                cards=[c for n,c in enumerate(cards) if checks.item(n).checkState()==Qt.Checked]
            prompt=ai.context(r,selected,cards,prev,self.query.toPlainText(),task)
            sources.append((r['pos'],selected,r['id'],r['rev']))
            if prev:sources.append((previous['pos'],prev,previous['id'],previous['rev']))
            for c in cards:
                if c.get('source') and c.get('quote'):sources.append((None,c['quote'],c['source'],None))
        d,l=dialog(self,'외부 전송 및 결제 확인' if paid else '내 PC에서 분석할 내용',670,590)
        view=area(prompt);view.setReadOnly(True);l.addWidget(label(f"{s['engine']}   /   {task}   /   {len(prompt):,}자",'bold'));l.addWidget(view)
        charge=0
        if paid:
            s['limit']=ai.output_limit(task,selected,s['effort'],s['limit'])
            if len(prompt)>30000 or s['limit']>16000:
                l.addWidget(label('요청 한도는 입력 30,000자, 출력 16,000토큰입니다. 원고 일부를 선택하거나 참고 자료를 줄여 주세요.','amber',True))
                l.addWidget(btn('닫기',d.reject));d.exec();return
            if s['limit']!=self.settings['limit']:
                l.addWidget(label(f"추론과 답변이 출력 한도를 함께 사용합니다. 이번 승인에만 {self.settings['limit']:,} → {s['limit']:,}토큰으로 늘립니다. 비용을 줄이려면 취소 후 추론 단계를 낮춰 주세요.",'amber',True))
            n,cost,maximum=ai.quote(prompt,s['limit'])
            used=ai.allowance(self.store)
            if used['unknown']:
                l.addWidget(label(f"오늘 사용량 미확인 {used['unknown']}건 / US$ {used['held']:.4f}을 예산에서 따로 확보했습니다. 실제 청구액은 확인되지 않았습니다.",'amber',True))
            note=f"{ai.MODEL_ID}   /   {s['effort']}   /   예상 입력 {n:,}토큰, 최대 출력 {s['limit']:,}토큰\n이번 출력 상한 기준 약 US$ {cost:.4f}    /    오늘 추정 US$ {used['spent']:.4f} 사용\n보수적 요청 예산 US$ {maximum:.4f}    /    이 서재 일일 상한 US$ {s['budget']:.2f}\n이 내용을 OpenAI에 보냅니다. 실제 비용과 다를 수 있으며 서비스에 로그가 남을 수 있습니다."
            l.addWidget(label(note,'muted',True))
            if summary:=self.sharedSpend():l.addWidget(label(summary,'muted',True))
            if used['spent']+used['held']+maximum>s['budget']:
                l.addWidget(label('유보액과 이번 요청을 합치면 오늘 예산을 초과합니다. 전송하지 않습니다.','amber',True));l.addWidget(btn('닫기',d.reject));d.exec();return
        else:l.addWidget(label('분석 범위가 너무 길면 원고를 일부 선택한 뒤 다시 시도하세요. 유료 API로 자동 전환되지 않습니다.','muted',True))
        l.addLayout(endrow(d,'유료 요청 1회 승인' if paid else '내 PC에서 실행'))
        if not d.exec():return
        if task not in ai.TASKS or self.task.currentText()!=task:return
        if self.running or self.eid!=r['id'] or self.editor.toPlainText()!=r['body']:
            return msg(self,'요청 중이거나 검토 중 원고가 바뀌었습니다. 새 요청을 보내지 않았습니다.')
        receipt={};secret=self.aikey if paid else ''
        book=r['book']
        try:
            keepHistory=self.store.pref(book,'keep',False)
            if paid:
                with self.store.db:
                    self.store.db.execute('begin immediate')
                    if self.store.pref(book,'locked',False):return
                    used=ai.allowance(self.store)
                    if used['spent']+used['held']+maximum<=s['budget']:
                        charge=self.store.db.execute('insert into charges(stamp,model,task,effort,status,usage,reserved) values(?,?,?,?,?,?,?)',(now(),ai.MODEL_ID,task,s['effort'],'요청 시작','',maximum)).lastrowid
                if not charge:return msg(self,'남은 예산이 달라져 전송하지 않았습니다.')
        except sqlite3.Error:return msg(self,'서재에 요청 기록을 저장할 수 없어 전송하지 않았습니다. 저장 공간과 파일 사용 상태를 확인하세요.')
        self.running=True;self.sendBtn.setEnabled(False)
        self.aiPending=book
        self.showAIResult()
        def finish(result,error):
            self.running=False;self.aiPending=None;self.sendBtn.setEnabled(True)
            notices=[]
            if charge:
                usage=receipt.get('usage','')
                if error:usage=(usage+' / ' if usage else '')+receipt.get('reason','답변 처리 실패')
                if 'cost' not in receipt:notices.append('사용량 미확인 / 이번 요청 예산을 유보했습니다.')
                try:
                    with self.store.db:self.store.db.execute('update charges set status=?,usage=?,cost=? where id=?',('실패' if error else '완료',usage,receipt.get('cost'),charge))
                except sqlite3.Error:
                    notices.append('사용 기록 저장 실패 / 요청 예산은 유보됩니다. '+usage)
            if not error and keepHistory:
                try:
                    if self.store.pref(book,'keep',False):
                        self.store.record(book,'AI 기록',dict(name=task,body=result['text'],sourceText=r['body']),r['id'])
                except (sqlite3.Error,ValueError,OSError):
                    notices.append('AI 의견 저장 실패 / 종료 전에 답변을 따로 복사하세요.')
            if error:
                session=self.aiSessions.setdefault(book,{})
                session['error']='이번 요청 실패 / '+error
            else:
                quotes=[]
                for q in result['quotes']:
                    original=next((e for _,t,e,_ in sources if q and q in t),None)
                    if original:quotes.append((original,q))
                proof='\n\n참고 자료와 글자가 일치하는 인용\n'+'\n'.join(ai.display_quote(q) for q in result['quotes']) if result['quotes'] else '\n\n확인된 원문 인용 없음'
                if result['unverified']:proof+=f"\n일치하지 않는 인용 {result['unverified']}개 제외"
                session=self.aiSessions[book]=dict(answer=(r,i,j,task,result['text']),proof=proof,quotes=quotes)
            session['notice']='\n'.join(notices)
            if self.bid==book:self.showAIResult()
        try:self.worker(lambda:ai.paid(prompt,secret,s['effort'],s['limit'],receipt) if paid else ai.local(prompt,s),finish)
        except RuntimeError:
            receipt.update(cost=0,reason='전송 전 중단')
            finish(None,'작업을 시작할 수 없어 요청을 보내지 않았습니다.')

    def showAIResult(self):
        session=self.aiSessions.get(self.bid,{})
        pending=self.aiPending==self.bid
        self.aiResult=None if pending else session.get('answer')
        if self.aiResult and self.aiResult[3] not in ai.TASKS:
            self.aiResult=None;session={}
        self.quotes=session.get('quotes',[]);self.nextQuote=0
        self.jumpProof.setText('근거 구절 보기')
        lines=[session.get('error',''),session.get('notice','')]
        if pending:lines=['처리 중입니다. 높은 추론 단계나 긴 원고는 수 분 걸릴 수 있습니다. 다른 회차를 열거나 계속 집필해도 됩니다.']
        elif self.aiResult:
            r,i,j,task,text=self.aiResult
            if session.get('error'):lines.append('\n이전 답변')
            lines.append(f"{r['pos']}화  /  {task}    (AI 제안, 사실 확인 필요)\n\n"+text+session['proof'])
        self.aiView.setPlainText('\n'.join(filter(None,lines)))
        self.aiActions()

    def aiActions(self):
        match=False
        if self.aiResult:
            r,i,j,task,text=self.aiResult
            match=task in ai.TASKS and r['id']==self.eid and r['body']==self.editor.toPlainText() and not self.editor.composing
        self.keepBtn.setEnabled(match)
        self.applyBtn.setEnabled(match and not self.readonly and task in ai.EDIT_TASKS)
        self.jumpProof.setVisible(match and bool(self.quotes))
        self.applyBtn.setToolTip('요청 당시의 원고에서만 적용할 수 있습니다.' if self.aiResult and not match else '')
    def jumpQuote(self):
        r,i,j,task,text=self.aiResult
        if self.eid!=r['id'] or r['body']!=self.editor.toPlainText():return msg(self,'요청 당시 원고와 다릅니다.')
        e,q=self.quotes[self.nextQuote%len(self.quotes)]
        if e!=self.eid:
            if q not in self.store.ep(e).get('body',''):return msg(self,'근거 구절이 변경되었습니다.')
            self.nextQuote+=1;return self.preview(e,q)
        start=r['body'].find(q,i,j)
        if start<0:start=r['body'].index(q)
        self.select(start,start+len(q));self.nextQuote+=1
        self.jumpProof.setText(f'근거 구절 보기  {1+(self.nextQuote-1)%len(self.quotes)}/{len(self.quotes)}')
    def keepAI(self):
        if not self.aiResult or self.aiResult[3] not in ai.TASKS:return
        r,i,j,task,text=self.aiResult
        if r['id']!=self.eid or r['body']!=self.editor.toPlainText():return msg(self,'요청한 회차 또는 원고가 달라졌습니다.')
        self.cardEdit(kind='메모',name=f"{r['pos']}화 {task}",detail=text)
    def compareAI(self):
        if not self.aiResult:return
        task=self.aiResult[3]
        if task not in ai.EDIT_TASKS or task not in ai.TASKS:return
        self.guide('compareAI')
        r,i,j,task,text=self.aiResult
        if self.readonly or self.eid!=r['id'] or r['body']!=self.editor.toPlainText():return msg(self,'다른 원고이거나 수정 또는 발행된 원고입니다. 자동 반영하지 않습니다.')
        d,l=dialog(self,'원문과 제안 비교',870,570);before=area(r['body'][i:j]);before.setReadOnly(True);after=area(text)
        l.addLayout(box(col(label('기존 원고'),before),col(label('적용할 문장'),after)));l.addLayout(endrow(d,'선택 범위 교체'))
        if d.exec() and after.toPlainText().strip():
            if task not in ai.TASKS:return
            if self.readonly or self.editor.composing or self.eid!=r['id'] or self.editor.toPlainText()!=r['body']:
                return msg(self,'비교하는 동안 원고가 변경되거나 잠겼습니다. 반영하지 않았습니다.')
            try:
                saved=self.store.ep(self.eid)
                if saved['body']!=r['body'] or saved['state']=='발행':
                    return msg(self,'저장된 원고가 변경되거나 잠겼습니다. 반영하지 않았습니다.')
                self.store.snap(self.eid,'AI 반영 전')
            except (sqlite3.Error,OSError,ValueError):
                return msg(self,'기존 원고 판본을 저장하지 못해 수정안을 반영하지 않았습니다.')
            cursor(self.editor,i,j).insertText(after.toPlainText())
            self.flush();self.applyBtn.setEnabled(False)
