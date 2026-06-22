#!/usr/bin/env python3
"""
Fix the Total Average calculation in edit_votes.html
"""

def fix_edit_votes():
    # Read the file with UTF-8 encoding
    with open(r'c:\tab_28\asda\tabulation_updated_288\tabb\templates\edit_votes.html', 'r', encoding='utf-8') as f:
        content = f.read()
    
    old_function = '''function calculateAverage(contestantId) {
            var totalWeightedScore = 0;
            var totalWeight = 0;
            criteriaData.forEach(function(crit) {
                var input = document.querySelector('input[name="score"][data-contestant="' + contestantId + '"][data-criterion="' + crit.id + '"]');
                if (input && input.value) {
                    var score = parseFloat(input.value) || 0;
                    var weight = parseFloat(crit.weight) || 0;
                    totalWeightedScore += score * weight;
                    totalWeight += weight;
                }
            });
            var average = totalWeight > 0 ? (totalWeightedScore / totalWeight).toFixed(1) : 0;
            var averageDiv = document.querySelector('.average-score[data-contestant-id="' + contestantId + '"]');
            if (averageDiv) {
                averageDiv.textContent = 'Total Average: ' + average;
            }
        }'''
    
    new_function = '''function calculateAverage(contestantId) {
            var totalScore = 0;
            var hasScores = false;
            criteriaData.forEach(function(crit) {
                var input = document.querySelector('input[name="score"][data-contestant="' + contestantId + '"][data-criterion="' + crit.id + '"]');
                if (input && input.value) {
                    var score = parseFloat(input.value) || 0;
                    totalScore += score;
                    hasScores = true;
                }
            });
            var average = hasScores ? totalScore.toFixed(2) : 0;
            var averageDiv = document.querySelector('.average-score[data-contestant-id="' + contestantId + '"]');
            if (averageDiv) {
                averageDiv.textContent = 'Total Average: ' + average;
            }
        }'''
    
    if old_function not in content:
        print("ERROR: Could not find the old calculateAverage function in edit_votes.html")
        return False
    
    content = content.replace(old_function, new_function)
    
    # Write back with UTF-8 encoding
    with open(r'c:\tab_28\asda\tabulation_updated_288\tabb\templates\edit_votes.html', 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("Successfully fixed edit_votes.html")
    return True

if __name__ == '__main__':
    success = fix_edit_votes()
    if success:
        print("✓ edit_votes.html fixed!")
    else:
        print("✗ Failed to fix edit_votes.html")
