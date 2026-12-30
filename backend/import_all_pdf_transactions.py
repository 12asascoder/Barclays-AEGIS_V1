"""
Complete PDF Transaction Import - Extracts ALL transactions from all 48 pages
"""
import os
import re
import sys
from datetime import datetime
from app.core.config import settings
from app.db.session import get_session
from app.services.ai_service import generate_sar
from app.models import Customer, Account, Transaction, Case, CaseStatus, User

import pdfplumber

db = get_session()

PDF_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'testpdf.pdf')
PDF_PASSWORD = settings.PDF_PASSWORD

def parse_amount(amount_str):
    """Parse amount string to float"""
    if not amount_str or amount_str.strip() == '':
        return 0.0
    # Remove commas and convert
    clean_str = amount_str.replace(',', '').strip()
    try:
        return float(clean_str)
    except:
        return 0.0

def parse_date(date_str):
    """Parse date string to datetime"""
    if not date_str:
        return datetime.now()
    
    try:
        # Format: DD/MM/YY
        return datetime.strptime(date_str, '%d/%m/%y')
    except:
        try:
            # Format: DD/MM/YYYY
            return datetime.strptime(date_str, '%d/%m/%Y')
        except:
            return datetime.now()

def extract_all_transactions_from_pdf():
    """Extract ALL transactions from the PDF"""
    print(f"📄 Opening PDF: {PDF_PATH}")
    
    all_transactions = []
    previous_balance = 0.0
    
    with pdfplumber.open(PDF_PATH, password=PDF_PASSWORD) as pdf:
        print(f"✓ PDF has {len(pdf.pages)} pages")
        
        for page_num, page in enumerate(pdf.pages, 1):
            print(f"\n📃 Processing Page {page_num}...")
            
            # Extract text and look for transaction patterns
            text = page.extract_text()
            
            if not text:
                continue
            
            # Look for transaction patterns in text
            # Pattern: Date followed by narration, amount, and balance
            # Example: 23/08/24 NEFTCR-IDFB0010201... IDFBH24236607640 23/08/24 20,000.00 20,000.00
            
            lines = text.split('\n')
            
            for line in lines:
                # Look for lines with dates (DD/MM/YY format)
                date_match = re.search(r'(\d{2}/\d{2}/\d{2})', line)
                
                if not date_match:
                    continue
                
                # Skip header lines
                if 'WithdrawalAmt' in line or 'DepositAmt' in line or 'Date' == line.strip():
                    continue
                
                txn_date = date_match.group(1)
                
                # Extract amounts (look for patterns like 20,000.00 or 560.00)
                amounts = re.findall(r'[\d,]+\.\d{2}', line)
                
                if not amounts:
                    continue
                
                # Get narration (text between date and amounts)
                narration_start = line.find(txn_date) + len(txn_date)
                
                # Find where amounts start
                first_amount_pos = line.find(amounts[0])
                if first_amount_pos > narration_start:
                    narration = line[narration_start:first_amount_pos].strip()
                else:
                    narration = "Transaction"
                
                # Parse amounts
                # Last amount is usually closing balance
                # Second-to-last might be deposit or withdrawal
                if len(amounts) >= 2:
                    closing_balance = parse_amount(amounts[-1])
                    
                    # The running balance says which way the money moved
                    amount = parse_amount(amounts[0])
                    txn_type = 'deposit' if closing_balance > previous_balance else 'withdrawal'
                    previous_balance = closing_balance
                    
                    if amount > 0:
                        transaction = {
                            'date': txn_date,
                            'value_date': txn_date,
                            'narration': narration[:500],
                            'ref_no': '',
                            'amount': amount,
                            'txn_type': txn_type,
                            'balance': closing_balance,
                            'page': page_num
                        }
                        
                        all_transactions.append(transaction)
    
    print(f"\n✅ Extracted {len(all_transactions)} transactions from PDF")
    return all_transactions

def counterparty(narration):
    """The other party's name, when the bank's text has one, e.g. UPI-GOOGLEINDIA 0000424045804241"""
    match = re.match(r'(?:UPI|NEFTCR-[^-]+|IMPS-\d+)-([^-\d][^-]*?)(?:-|\s+\d|$)', narration)
    return match and match[1].strip()[:200]

def import_all_transactions():
    """Import all transactions into AEGIS"""
    print("\n" + "="*80)
    print("🚀 COMPLETE PDF TRANSACTION IMPORT")
    print("="*80)
    
    # Extract all transactions
    transactions = extract_all_transactions_from_pdf()
    
    if not transactions:
        print("❌ No transactions found!")
        return
    
    # Create or get customer
    customer_id = "CUST-PDF-FULL-001"
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    
    if not customer:
        customer = Customer(
            customer_id=customer_id,
            name="Arnav Puggal - Complete Account Statement",
            risk_rating=3
        )
        db.add(customer)
        db.flush()
        print(f"✓ Created customer: {customer.name}")
    
    # Create account
    account_id = "ACC-PDF-FULL-001"
    account = db.query(Account).filter(Account.account_id == account_id).first()
    
    if not account:
        account = Account(
            account_id=account_id,
            customer_id=customer.id,
            account_type="savings",
            balance=transactions[-1]['balance']
        )
        db.add(account)
        db.flush()
        print(f"✓ Created account: {account.account_id}")
    
    # Import all transactions
    print(f"\n📥 Importing {len(transactions)} transactions...")
    imported_count = 0
    
    for i, txn_data in enumerate(transactions, 1):
        try:
            txn_id = f"PDF-FULL-TXN-{i:05d}"
            
            # Check if already exists
            existing = db.query(Transaction).filter(Transaction.txn_id == txn_id).first()
            if existing:
                continue
            
            txn_date = parse_date(txn_data['date'])
            
            txn = Transaction(
                txn_id=txn_id,
                account_id=account.id,
                amount=txn_data['amount'],
                txn_type=txn_data['txn_type'],
                meta_data=f"Page: {txn_data['page']} | {txn_data['narration']} | Ref: {txn_data['ref_no']} | Balance: {txn_data['balance']}",
                timestamp=txn_date,
                counterparty=counterparty(txn_data['narration']),
                direction='in' if txn_data['txn_type'] == 'deposit' else 'out',
                screened_at=datetime.utcnow()  # this script opens the case itself
            )
            db.add(txn)
            imported_count += 1
            
            if i % 100 == 0:
                print(f"   ✓ Imported {i}/{len(transactions)} transactions...")
        
        except Exception as e:
            print(f"   ⚠️  Error importing transaction {i}: {e}")
            continue
    
    db.flush()
    print(f"\n✅ Successfully imported {imported_count} transactions!")
    
    # Create case
    case_ref = "CASE-PDF-FULL-001"
    existing_case = db.query(Case).filter(Case.case_ref == case_ref).first()
    
    if not existing_case:
        case = Case(
            case_ref=case_ref,
            customer_id=customer.id,
            status=CaseStatus.in_review,
            title="Complete Account Statement Analysis - 48 Pages",
            description=f"Comprehensive analysis of all {len(transactions)} transactions from complete bank statement (Pages 1-48)"
        )
        db.add(case)
        db.flush()
        print(f"✓ Created case: {case.case_ref}")
        
        # Generate the report through the same pipeline the app uses
        author = db.query(User).filter(User.username == "analyst1").one()
        case.assigned_to = author.id
        sar = generate_sar(db, case.id, author.id)
        print(f"✓ Created SAR: {sar.sar_ref}")
    
    db.commit()
    
    print("\n" + "="*80)
    print("✅ COMPLETE PDF IMPORT FINISHED!")
    print("="*80)
    print(f"   Customer: {customer_id}")
    print(f"   Account: {account_id}")
    print(f"   Transactions: {imported_count}")
    print(f"   Case: {case_ref}")
    print("="*80)

if __name__ == "__main__":
    if not PDF_PASSWORD:
        sys.exit("Skipped the test bank statement: set PDF_PASSWORD in .env to load it")
    import_all_transactions()
